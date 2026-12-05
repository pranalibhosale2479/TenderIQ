from django.test import TestCase, Client
from django.core.files.uploadedfile import SimpleUploadedFile
from pathlib import Path
import csv, io
from .models import TenderPackage
from .extraction import process_package, condition_numbers, condition_record, condition_category, condition_values, canonical_technical_field, numeric_measurement, technical_measurements, normalize_technical_requirements, extract_requirements
class ApiTests(TestCase):
    def test_dashboard_uses_bundled_react_asset(self):
        response=Client().get('/')
        self.assertEqual(response.status_code,200)
        self.assertContains(response,'/static/tenderiq/app.js')
        self.assertTrue((Path(__file__).resolve().parent.parent/'frontend/static/tenderiq/app.js').exists())
    def test_health(self): self.assertEqual(Client().get('/api/health/').status_code,200)
    def test_requires_files(self): self.assertEqual(Client().post('/api/packages/').status_code,400)
    def test_csv_package_and_source_refs(self):
        data=b'Item,Description,Value\n1,Pump discharge,45 m3/h\n'
        res=Client().post('/api/packages/',{'files':[SimpleUploadedFile('schedule.csv',data,content_type='text/csv')]})
        self.assertEqual(res.status_code,201); body=res.json()['result']; self.assertEqual(body['documents'][0]['document_type'],'technical_specification')
        self.assertEqual(body['extraction_mode'],'basic'); self.assertFalse(body['ai_assisted'])
        self.assertTrue(body['analysis']['technical_requirements']); self.assertIsNotNone(body['analysis']['technical_requirements'][0]['source']['filename'])
        source_id=body['analysis']['technical_requirements'][0]['source']['document_id']
        self.assertEqual(Client().get(f'/api/sources/{source_id}/').status_code,200)
        csv_res=Client().get(f"/api/packages/{res.json()['id']}/?export=csv"); self.assertIn('numeric_values,payment_milestones,status,confidence,filename',csv_res.content.decode())
        csv_rows=list(csv.reader(io.StringIO(csv_res.content.decode()))); self.assertTrue(all(len(row)==len(csv_rows[0]) for row in csv_rows))
        json_res=Client().get(f"/api/packages/{res.json()['id']}/?export=json"); self.assertEqual(json_res['Content-Type'].split(';')[0],'application/json'); self.assertIn('attachment',json_res['Content-Disposition'])
    def test_rejects_unsupported(self):
        res=Client().post('/api/packages/',{'files':[SimpleUploadedFile('x.exe',b'x')]})
        self.assertIn(res.json()['result']['errors'][0]['error'],'Unsupported file type: .exe')
    def test_workspace_sample_pumps_and_corrigendum(self):
        root=Path(__file__).resolve().parent.parent/'tender_01'
        names=['NIT_Tender_Document_WTP45_Vol-I.pdf','BOQ_Schedule-B.xlsx','Corrigendum_01_dt_01.12.2026.pdf']
        if not all((root/n).exists() for n in names): self.skipTest('Workspace sample package not present')
        uploads=[SimpleUploadedFile(n,(root/n).read_bytes()) for n in names]
        result=process_package(uploads); analysis=result['analysis']
        pump_ids={p['pump_id'] for p in analysis['pumps']}
        self.assertTrue({'DS-01','DS-02','DS-04','DS-06','DS-07','DS-08'}.issubset(pump_ids))
        changes=analysis['corrigenda']
        self.assertEqual(len(changes),4)
        self.assertTrue(any('29-12-2026' in c['revised_provision'] for c in changes))
        self.assertTrue(all(c.get('authoritative_document') for c in changes))
        self.assertTrue(all(r.get('source',{}).get('filename') for r in analysis['technical_requirements']))
        pump_map={p['pump_id']:p for p in analysis['pumps'] if p.get('pump_id')}
        self.assertTrue({f'DS-{n:02d}' for n in range(1,9)}.issubset(pump_map))
        for ds in ('DS-01','DS-02','DS-03','DS-04','DS-05'):
            self.assertTrue(any(r.get('pump_id')==ds for r in analysis['technical_requirements']))
        fire_pumps=[pump_map[ds] for ds in ('DS-06','DS-07','DS-08')]
        self.assertEqual(len({p['pump_id'] for p in fire_pumps}),3)
        self.assertTrue(all(any(i['source'].get('sheet')=='Schedule-B' and i['source'].get('row') for i in p.get('boq_items',[])) for p in fire_pumps))
        revised=[r for r in analysis['technical_requirements'] if r.get('pump_id')=='DS-02' and r.get('status')=='revised']
        self.assertTrue(any(r['field']=='rated_head' and '72 m' in r['value_original'] and r.get('effective_status')=='active' for r in revised))
        self.assertTrue(any(r['field']=='operating_head_range' and '68 m' in r['value_original'] and '76 m' in r['value_original'] and {v['value'] for v in r['normalized_values']}=={68,76} for r in revised), [(r.get('field'),r.get('field_original'),r.get('value_original')) for r in revised])
        revised_ds04=[r for r in analysis['technical_requirements'] if r.get('pump_id')=='DS-04' and r.get('status')=='revised']
        self.assertTrue(any({v['value'] for v in r['normalized_values']}=={0,315} and 'LPH' in r['value_original'] for r in revised_ds04))
        self.assertTrue(any(r.get('pump_id')=='DS-02' and r['field']=='rated_head' and r['status']=='superseded' for r in analysis['technical_requirements']))
        self.assertFalse(any(r.get('pump_id') in ('DS-01','DS-03','DS-05','DS-06','DS-07','DS-08') and r.get('status')=='revised' and r.get('authoritative_document')=='Corrigendum_01_dt_01.12.2026.pdf' for r in analysis['technical_requirements']))
        conditions=analysis['bid_conditions']
        emd=[c for c in conditions if c['condition_type']=='emd_amount' and c['numeric_value']==1850000]
        self.assertTrue(emd); self.assertEqual(emd[0]['unit'],'INR'); self.assertEqual(emd[0]['page_number'],3)
        self.assertTrue(emd[0]['source'].get('filename')); self.assertIsNotNone(emd[0]['source'].get('page'))
        self.assertTrue(any(c['condition_type']=='bid_submission_deadline' and '29-12-2026' in (c.get('actual_requirement') or '') and c['status']=='revised' and c.get('original_value') and c.get('revised_value') for c in conditions))
        self.assertTrue(any(c['condition_type']=='technical_bid_opening' and '31-12-2026' in (c.get('actual_requirement') or '') for c in conditions))
        experience=[c for c in conditions if c['condition_type']=='eligibility_experience' and c['page_number']==7]
        thresholds={v['value'] for c in experience for v in c['numeric_values'] if v['unit']=='%'}
        self.assertTrue({40,50,80}.issubset(thresholds))
        proven=next(c for c in experience if 'proven design' in (c.get('actual_requirement') or '').lower())
        self.assertEqual({(v['value'],v['unit']) for v in proven['numeric_values'] if v['unit'] in ('years','installations')},{(2,'years'),(2,'installations')})
        termination=[c for c in conditions if c['condition_type']=='termination_conditions' and c['page_number']==9]
        self.assertTrue(any(any(v['value']==30 and v['unit']=='days' for v in c['numeric_values']) for c in termination))
        self.assertTrue(all(c['status']=='extracted' for c in experience))
        payment=[c for c in conditions if c['condition_type']=='payment_terms' and c['page_number']==10]
        combined={tuple((p['value'],p.get('applies_to')) for p in m['percentages']) for c in payment for m in c['payment_milestones']}
        self.assertIn(((20,'supply'),(60,'erection')),combined)
        self.assertIn(((15,'supply'),(30,'erection')),combined)
        self.assertIn(((5,'supply'),(10,'erection')),combined)
        payment_milestone_records=[c for c in payment if c.get('payment_milestones')]
        self.assertEqual(len(payment_milestone_records),5)
        self.assertTrue(all(len(c['payment_milestones'])==1 for c in payment_milestone_records))
        self.assertEqual(sum(m.get('value_status')=='nil_as_stated' for c in payment_milestone_records for m in c['payment_milestones']),1)
        stage5=next(m for c in payment_milestone_records for m in c['payment_milestones'] if '3 months' in m['milestone'])
        self.assertEqual({(v['value'],v.get('applies_to')) for v in stage5['percentages']},{(5,'supply'),(10,'erection')})
        self.assertTrue(any(v['value']==3 and v['unit']=='months' for v in stage5['other_values']))
        self.assertTrue(any(c['condition_type']=='payment_terms' and c['page_number']==9 and any(v['value']==30 and v['unit']=='days' for m in c['payment_milestones'] for v in m['other_values']) for c in conditions))
        self.assertTrue(all(c['original_statement']==c['actual_requirement'] for c in payment if c.get('actual_requirement')))
        self.assertTrue(any(c['condition_type']=='emd_exemption' and c['page_number']==3 for c in conditions))
        checklist=[c for c in conditions if 'scanned copy of emd' in (c.get('actual_requirement') or '').lower()]
        self.assertTrue(checklist); self.assertTrue(all(c['condition_type']=='required_document' for c in checklist)); self.assertFalse(any(c['condition_type']=='emd_amount' and 'scanned copy' in (c.get('actual_requirement') or '').lower() for c in conditions))
        dlp=[c for c in conditions if c['condition_type']=='defect_liability']
        self.assertTrue(any(any(v['value']==24 and v['unit'].lower().startswith('month') for v in c['numeric_values']) and (c['page_number']==9 or any(ref.get('page')==9 for ref in c.get('source_refs',[]))) for c in dlp))
        after_sales=[c for c in conditions if c['condition_type']=='after_sales_service']
        self.assertTrue(any(c['page_number']==11 for c in after_sales)); self.assertTrue(any(c['page_number']==24 for c in after_sales))
        self.assertFalse(any(c['condition_type']=='defect_liability' and 'service cent' in (c.get('actual_requirement') or '').lower() for c in conditions))
        self.assertTrue(all(c.get('source',{}).get('filename') and (c['page_number'] or c['row']) for c in conditions))
        physical=[c for c in conditions if c['condition_type']=='physical_documents_deadline' and c['page_number']==3]
        self.assertEqual(len(physical),1)
        self.assertIn('within 3 working days',(physical[0].get('actual_requirement') or '').lower())
        self.assertFalse(any(c['condition_type']=='physical_documents_deadline' and 'critical dates' in (c.get('actual_requirement') or '').lower() for c in conditions))
        self.assertTrue(any(c['condition_type']=='technical_specification' and c['page_number']==13 and 'impeller' in (c.get('actual_requirement') or '').lower() for c in conditions))
        self.assertTrue(any(c['condition_type']=='performance_testing' and c['page_number']==10 for c in conditions))
        self.assertTrue(any(c['condition_type']=='eligibility_local_procurement' and c['page_number']==7 for c in conditions))
        self.assertTrue(any(c['condition_type']=='operational_reporting' and c['page_number']==10 for c in conditions))
        self.assertEqual(sum(c['condition_type']=='after_sales_service' and c['page_number']==11 for c in conditions),1)
        self.assertFalse(any(c['condition_type']=='emd_exemption' and 'technical bid' in (c.get('actual_requirement') or '').lower() for c in conditions))
        self.assertTrue(all(r.get('normalized_unit') is None or r.get('unit_original') for r in analysis['technical_requirements']))



class ExtractionUnitTests(TestCase):
    def test_clause_meaning_overrides_ambiguous_keywords(self):
        self.assertEqual(condition_category('', 'Additional Performance Security shall be 15% where bid price is below estimated cost.'), 'additional_performance_security')
        self.assertEqual(condition_category('', 'Technical capacity: works within the last 7 years ending on the last day of bid submission; three works at 40%.'), 'eligibility_experience')
        self.assertEqual(condition_category('', 'Employer may terminate if commencement is not within 30 days of LoA.'), 'termination_conditions')
        checklist='Technical bid shall comprise scanned copy of EMD and tender fee payment proof / exemption certificate.'
        self.assertEqual(condition_category('', checklist), 'required_document')
        self.assertNotEqual(condition_category('', checklist), 'emd_amount')
        self.assertEqual(condition_category('', 'OEM service centre with trained service engineers and service distance from Devgarh, to be established within 3 months of LoA until DLP.'), 'after_sales_service')
        self.assertEqual(condition_category('', 'The defect liability period shall be 24 months from commissioning.'), 'defect_liability')
        self.assertEqual(condition_category('', 'Impellers shall be dynamically balanced and secured to the shaft.'), 'technical_specification')
        self.assertEqual(condition_category('', 'The Contractor shall guarantee pump capacity, head, efficiency and power; testing shall be carried out at works.'), 'performance_testing')
        self.assertEqual(condition_category('', 'Class-I local supplier with minimum local content and purchase preference.'), 'eligibility_local_procurement')
        self.assertEqual(condition_category('', 'Maintain operating log books and submit monthly reports.'), 'operational_reporting')

    def test_condition_numbers_preserve_currency_percent_and_duration(self):
        self.assertEqual(condition_numbers('EMD: Rs. 18,50,000'), (1850000, 'INR'))
        self.assertEqual(condition_numbers('Security shall be 5%'), (5.0, '%'))
        self.assertEqual(condition_numbers('within 15 (Fifteen) months'), (15.0, 'months'))
        values=condition_values('EMD Rs. 18,50,000 and security 5%')
        self.assertEqual([(v['value'],v['unit']) for v in values],[(1850000,'INR'),(5,'%')])
        self.assertIn('EMD',values[0]['context']); self.assertIn('security',values[1]['context'])
        repeated=condition_record({'filename':'security.pdf','document_id':'b'*32},'additional_performance_security','Additional Performance Security is 15% of contract value; threshold is 15% of contract value.',page=1)
        self.assertEqual(sum(v['value']==15 and v['unit']=='%' for v in repeated['numeric_values']),1)

    def test_technical_parameter_values_and_units(self):
        self.assertEqual(canonical_technical_field('Discharge size','DN 350'), 'connection_size')
        self.assertEqual(canonical_technical_field('Flow','DN 400'), 'connection_size')
        for material in ('CI IS 210','SS 410','Bronze IS 318','SS CF8M','MS IS 2062'):
            self.assertEqual(canonical_technical_field('Pump type',material), 'material_of_construction')
        self.assertEqual(numeric_measurement('3 phase, 50 Hz','Hz','frequency'), (50,'Hz'))
        for rating in ('IP55','IP68'):
            self.assertEqual(numeric_measurement(rating,None,'protection rating'),(None,None))
        self.assertEqual(numeric_measurement('IE3',None,'motor efficiency'),(None,None))
        self.assertEqual(numeric_measurement('95%', '%', 'pump efficiency'),(95,'%'))
        power=technical_measurements('15% margin above maximum BKW; minimum power 160 kW')
        self.assertIn((15,'%'),{(x['value'],x['unit']) for x in power})
        self.assertIn((160,'kW'),{(x['value'],x['unit']) for x in power})
        self.assertEqual(numeric_measurement('15% margin above maximum BKW; minimum power 160 kW','kW','motor power'),(160,'kW'))
        self.assertEqual({x['value'] for x in technical_measurements('0 - 315 LPH')},{0,315})
        self.assertEqual(numeric_measurement('6 kg/cm2','kg/cm2','Pressure')[0],6)

    def test_section_number_noise_and_unassigned_uncertainty(self):
        docs=[{'filename':'spec.pdf','document_id':'c'*32,'document_type':'technical_specification','pages':[{'page':1,'section':None,'tables':[],'text':'5.3 Performance\n6.2 Pump Data\n6.4 Motor Data\n6.7 Accessories'}],'sheets':[]}]
        analysis=extract_requirements(docs)
        self.assertFalse(analysis['technical_requirements'])
        requirements=[{'category':'technical','pump_id':None,'field':'frequency','value_original':None,'unit_original':None,'status':'uncertain','confidence':0.35,'source':{'filename':'spec.pdf','page':4}}]
        normalize_technical_requirements(requirements,[])
        self.assertIsNone(requirements[0]['pump_id']); self.assertIsNone(requirements[0]['numeric_value'])
        self.assertEqual(requirements[0]['status'],'uncertain'); self.assertEqual(requirements[0]['source_refs'][0]['page'],4)

    def test_normalization_keeps_original_unit_and_source(self):
        req=[{'pump_id':'DS-X','field':'Rated discharge','value_original':'45 m3/hr','unit_original':'m3/hr','status':'extracted_candidate','confidence':0.8,'source':{'filename':'a.pdf','page':1}}]
        normalize_technical_requirements(req,[])
        self.assertEqual(req[0]['field'],'flow')
        self.assertEqual(req[0]['unit_original'],'m3/hr')
        self.assertEqual((req[0]['numeric_value'],req[0]['normalized_unit']),(45,'m³/h'))
        self.assertEqual(req[0]['source_refs'][0]['filename'],'a.pdf')

    def test_missing_condition_remains_null(self):
        doc={'filename':'notice.pdf','document_id':'a'*32}
        item=condition_record(doc,'bid_security_validity',None,page=2,status='not_found',source_excerpt='Clause 2.5')
        self.assertIsNone(item['actual_requirement'])
        self.assertIsNone(item['numeric_value'])
        self.assertEqual(item['status'],'not_found')
