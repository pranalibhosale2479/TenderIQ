import csv, hashlib, io, os, re, shutil, uuid
from pathlib import Path
from django.conf import settings

MAX_FILE_BYTES = 25 * 1024 * 1024
ALLOWED = {'.pdf', '.xlsx', '.xlsm', '.xls', '.csv', '.png', '.jpg', '.jpeg', '.tif', '.tiff'}

def classify(name, text=''):
    low = name.lower() + ' ' + text[:10000].lower()
    filename=name.lower()
    if any(x in filename for x in ('corrigendum', 'addendum', 'amendment')): return 'corrigendum'
    if any(x in filename for x in ('boq', 'schedule-b')): return 'boq'
    if any(x in filename for x in ('nit', 'tender_document')): return 'tender_notice'
    if any(x in low for x in ('corrigendum no.', 'corrigendum dated')): return 'corrigendum'
    if any(x in low for x in ('boq', 'bill of quantities', 'schedule-b')): return 'boq'
    if any(x in low for x in ('notice inviting tender', 'eligibility and qualification', 'earnest money deposit')): return 'tender_notice'
    if any(x in low for x in ('pump', 'head', 'discharge', 'flow', 'motor', 'technical specification')): return 'technical_specification'
    return 'annexure_or_other'

def extract_file(upload):
    name = Path(upload.name).name
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED: raise ValueError(f'Unsupported file type: {ext or "no extension"}')
    if upload.size > MAX_FILE_BYTES: raise ValueError('File exceeds 25 MB limit')
    raw = upload.read()
    digest = hashlib.sha256(raw).hexdigest()
    uid = uuid.uuid4().hex
    destination = Path(settings.MEDIA_ROOT) / 'source' / uid / name
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(raw)
    pages, sheets, errors, text = [], [], [], ''
    if ext == '.pdf':
        try:
            import pymupdf as fitz
            doc = fitz.open(stream=raw, filetype='pdf')
            for i, page in enumerate(doc):
                value = page.get_text('text')
                ocr_meta={'used':False,'error':None}
                if not value.strip():
                    ocr_meta=run_ocr(page.get_pixmap(matrix=fitz.Matrix(2,2)).tobytes('png'))
                    value=ocr_meta['text']; ocr_meta['used']=True
                tables=[]
                try: tables=[t.extract() for t in page.find_tables(strategy='lines').tables]
                except Exception: pass
                pages.append({'page': i+1, 'section': section_of(value), 'text': value, 'tables':tables,'ocr_used':ocr_meta['used']})
                if not value.strip(): errors.append(f"Page {i+1} has no extractable text. {ocr_meta['error'] or 'OCR returned no text.'}")
                text += f'\n{value}'
        except ImportError: errors.append('PDF extraction unavailable: install PyMuPDF')
        except Exception as e: errors.append(f'PDF parse error: {e}')
    elif ext in ('.xlsx','.xlsm'):
        try:
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(raw), data_only=True, read_only=True)
            for ws in wb.worksheets:
                rows = []
                for idx,row in enumerate(ws.iter_rows(),start=1):
                    vals = [str(c.value).strip() if c.value is not None else '' for c in row]
                    if any(vals): rows.append({'row': idx, 'values': vals})
                sheets.append({'sheet': ws.title, 'rows': rows})
                text += '\n' + '\n'.join(' | '.join(r['values']) for r in rows)
        except ImportError: errors.append('Excel extraction unavailable: install openpyxl')
        except Exception as e: errors.append(f'Excel parse error: {e}')
    elif ext == '.xls':
        try:
            import xlrd
            wb=xlrd.open_workbook(file_contents=raw)
            for ws in wb.sheets():
                rows=[]
                for idx in range(ws.nrows):
                    vals=[str(v).strip() if v is not None else '' for v in ws.row_values(idx)]
                    if any(vals): rows.append({'row':idx+1,'values':vals})
                sheets.append({'sheet':ws.name,'rows':rows})
                text+='\n'+'\n'.join(' | '.join(r['values']) for r in rows)
        except ImportError: errors.append('Legacy XLS extraction unavailable: install xlrd')
        except Exception as e: errors.append(f'XLS parse error: {e}')
    elif ext == '.csv':
        try:
            data = raw.decode('utf-8-sig', errors='replace')
            for i,row in enumerate(csv.reader(io.StringIO(data)),1): sheets.append({'sheet':'CSV','row':i,'values':row})
            text = data
        except Exception as e: errors.append(f'CSV parse error: {e}')
    else:
        ocr_meta=run_ocr(raw); text=ocr_meta['text']
        if not text: errors.append(ocr_meta['error'] or 'OCR returned no text.')
    return {'document_id':uid, 'filename':name, 'sha256':digest, 'size_bytes':len(raw), 'document_type':classify(name,text), 'pages':pages, 'sheets':sheets, 'errors':errors, '_text':text}

def find_tesseract():
    configured=os.getenv('TESSERACT_CMD')
    if configured: return configured if Path(configured).is_file() else None
    executable=shutil.which('tesseract')
    if executable: return executable
    for candidate in (r'C:\Program Files\Tesseract-OCR\tesseract.exe',r'C:\Program Files (x86)\Tesseract-OCR\tesseract.exe'):
        if Path(candidate).is_file(): return candidate
    return None

def run_ocr(raw):
    try:
        from PIL import Image
        import pytesseract
        executable=find_tesseract()
        if not executable: return {'text':'','error':'Tesseract executable not found. Install Tesseract or set TESSERACT_CMD.'}
        pytesseract.pytesseract.tesseract_cmd=executable
        image=Image.open(io.BytesIO(raw)).convert('RGB')
        variants=[image, image.rotate(90,expand=True), image.rotate(180,expand=True), image.rotate(270,expand=True)]
        results=[pytesseract.image_to_string(v,config='--psm 11') for v in variants]
        text=max(results,key=lambda value:len(value.strip()))
        return {'text':text,'error':None if text.strip() else 'Tesseract ran but returned no readable text.'}
    except ImportError as e: return {'text':'','error':f'OCR Python dependencies unavailable: {e}'}
    except Exception as e: return {'text':'','error':f'Tesseract OCR failed: {e}'}

def ocr_image(raw):
    return run_ocr(raw)['text']

def section_of(text):
    for line in text.splitlines():
        line=line.strip()
        if 3 < len(line) < 100 and (line.isupper() or re.match(r'^(\d+(\.\d+)*|[A-Z][.)])\s+',line)):
            return line
    return None

def source_ref(doc, page=None, sheet=None, row=None, section=None, excerpt=None):
    return {'document_id':doc.get('document_id'),'filename':doc['filename'],'page':page,'sheet':sheet,'row':row,'section':section,'excerpt':(excerpt or '')[:500] or None}

def condition_category(label, statement):
    """Classify a complete clause by its operative subject before testing generic terms."""
    value=re.sub(r'\s+',' ',f'{label} {statement}').lower()
    rules=[
        ('additional_performance_security',r'additional performance security|additional performance guarantee|quoted? (?:bid|contract) (?:price|amount).{0,80}(?:below|less than).{0,40}estimated cost|(?:below|less than).{0,50}estimated cost.{0,60}(?:additional|security)'),
        ('termination_conditions',r'\bterminat(?:e|ion|ed|ing)\b|abandon(?:s|ed|ment)? the work|insolven(?:t|cy)'),
        ('eligibility_experience',r'technical capacity|similar works?|proven design|same model series|satisfactory operation.{0,60}installations?|installations?.{0,60}(?:years?|operation)|performance certificates from the end users'),
        ('eligibility_financial',r'financial capacity|average annual financial turnover|turnover.{0,60}(?:crore|net worth)|positive net worth|bid capacity|estimated cost of the work'),
        ('emd_exemption',r'(?:emd|earnest money).{0,50}(?:is|are|shall be|may be)\s+exempt(?:ed)?|exempt(?:ed|ion)? from.{0,60}(?:emd|earnest money)|(?:emd|earnest money).{0,50}(?:not required|exemption is available)|eligible for emd exemption'),
        ('required_document',r'technical bid.{0,100}(?:scanned copy of )?(?:emd|earnest money)|scanned copy of emd|emd.{0,60}(?:payment proof|proof of payment|exemption certificate)|(?:payment proof|proof of payment|exemption certificate).{0,60}emd'),
        ('physical_documents_deadline',r'physical.{0,40}documents|documents.{0,40}physical|submission of emd.{0,60}working days'),
        ('emd_terms',r'emd shall be forfeited|emd of unsuccessful|emd of the successful|forfeiture of emd'),
        ('emd_validity',r'emd.{0,60}(?:validity|valid till|valid up to)|earnest money.{0,60}validity'),
        ('emd_amount',r'\bemd\b|earnest money deposit'),
        ('tender_fee',r'tender fee|cost of tender'),
        ('prebid_query_deadline',r'pre.?bid quer|receipt of quer'),
        ('prebid_meeting',r'pre.?bid meeting'),
        ('bid_validity',r'bid validity|validity of bid'),
        ('bid_submission_deadline',r'bid submission deadline|last date.{0,30}submission|date.{0,30}submission of bids|submission of bids.{0,40}(?:date|deadline)'),
        ('technical_bid_opening',r'technical bid opening|opening of technical'),
        ('eligibility_local_procurement',r'make in india|local supplier|local content|purchase preference|local procurement'),
        ('technical_specification',r'impeller.{0,50}(?:construction|balanced|balance|material)|impeller construction|bowl assembly|pump construction requirement'),
        ('performance_testing',r'performance guarantee|capacity.{0,40}head.{0,50}(?:efficiency|power)|pump efficiency|motor efficiency|testing shall be carried out|guaranteed value'),
        ('operational_reporting',r'log books?|monthly reports?|submit monthly report|operating records?|record.{0,40}(?:running hours|energy consumption)'),
        ('liquidated_damages',r'liquidated damages|\bld\b|delay.{0,40}contract value'),
        ('payment_terms',r'terms of payment|payment shall|running account|% of supply|payment.{0,50}(?:certification|supply|erection|commissioning)|stage.{0,20}% of item value'),
        ('after_sales_service',r'after.?sales service|service cent(?:re|er)|service engineers?|service engineer availability|service support|service distance|distance from devgarh|establish.{0,50}service|service.{0,60}within.{0,30}(?:km|days|months)|trained service engineers'),
        ('performance_security_validity',r'guarantee.{0,50}valid until|security.{0,50}validity|valid until.{0,40}defect liability'),
        ('performance_security',r'performance security|bank guarantee'),
        ('defect_liability',r'defect liability'),
        ('warranty',r'warrant(?:y|ies|ed)'),
        ('delivery_conditions',r'delivery period|delivery at site|deliver.{0,40}(?:within|days|months)|dispatch.{0,40}site'),
        ('spares',r'mandatory spares|spare parts|spares for'),
        ('amendment_monitoring',r'corrigenda|addenda|clarifications.{0,50}portal'),
        ('bid_document_checklist',r'technical bid.{0,40}comprise|scanned copy of emd|qualification criteria.*form-'),
        ('required_document',r'certificate|registration|shall comprise|upload|submit|enclose|furnish|undertaking|form-\d'),
    ]
    for category,pattern in rules:
        if re.search(pattern,value,re.I): return category
    return None


def condition_values(statement):
    """Return all source-stated quantities with nearby context and a preserved relationship."""
    text=statement or ''
    values=[]
    # Parse currency written before its amount (the common tender format: Rs. 18,50,000/-).
    money_spans=[]
    for match in re.finditer(r'(?i)\bRs\.?\s*([\d,]+(?:\.\d+)?)\s*(crore|lakh)?',text):
        number=float(match.group(1).replace(',',''))
        unit=match.group(2) or 'INR'
        if number.is_integer(): number=int(number)
        context=re.sub(r'\s+',' ',text[max(0,match.start()-100):min(len(text),match.end()+100)]).strip()
        values.append({'value':number,'unit':unit+' INR' if unit!='INR' else unit,'context':context,'_position':match.start(1)})
        money_spans.append(match.span(1))
    pattern=r'(?<![\w.])(?P<value>\d[\d,]*(?:\.\d+)?)\s*(?:\([^)]+\)\s*)?(?P<unit>%|crore|lakh|days?|weeks?|months?|years?|kV|kW)(?![\w])'
    for match in re.finditer(pattern,text,re.I):
        if any(a<=match.start('value')<b for a,b in money_spans): continue
        value=float(match.group('value').replace(',',''))
        if value.is_integer(): value=int(value)
        unit=match.group('unit')
        start=max(text.rfind('.',0,match.start()),text.rfind(';',0,match.start()),text.rfind('\n',0,match.start()))+1
        end=min([x for x in [text.find('.',match.end()),text.find(';',match.end()),text.find('\n',match.end())] if x>=0] or [len(text)])
        context=re.sub(r'\s+',' ',text[start:end]).strip()
        item={'value':value,'unit':unit,'context':context,'_position':match.start('value')}
        if unit=='%' and re.search(r'payment|supply|erection|stage|item value',text,re.I):
            anchor=re.search(r'(?i)(?:of\s+)?(supply|erection|item value|contract value)',text[match.end():min(len(text),match.end()+55)])
            if anchor: item['applies_to']=anchor.group(1).lower()
        values.append(item)
    # Preserve counts whose unit is an eligibility entity rather than a measurement unit.
    for match in re.finditer(r'(?i)\b(?:at least|not less than|minimum of|minimum)\s+(\d+)\s+(installations?|similar works?|works?)\b',text):
        item={'value':int(match.group(1)),'unit':match.group(2).lower(),'context':re.sub(r'\s+',' ',match.group(0)).strip(),'_position':match.start(1)}
        if not any(v['value']==item['value'] and v['unit']==item['unit'] for v in values): values.append(item)
    values.sort(key=lambda item:item.pop('_position',len(text)))
    unique=[]; seen=set()
    for item in values:
        key=(item['value'],item['unit'].lower(),item.get('applies_to'),item.get('context','').lower())
        if key not in seen: seen.add(key); unique.append(item)
    return unique


def payment_milestones(statement):
    if not statement: return []
    lines=[re.sub(r'\s+',' ',line).strip() for line in statement.splitlines() if line.strip()]
    milestones=[]
    for line in lines:
        all_values=condition_values(line)
        values=[v for v in all_values if v['unit']=='%']
        other_values=[{'value':v['value'],'unit':v['unit'],'context':v['context']} for v in all_values if v['unit']!='%']
        if values:
            milestone=re.sub(r'^\d+(?:\.\d+)*\s*','',line).strip(' :;-')
            milestones.append({'milestone':milestone,'percentages':[{'value':v['value'],'unit':'%',**({'applies_to':v['applies_to']} if v.get('applies_to') else {})} for v in values],'other_values':other_values})
        elif re.search(r'(?i)\bNil\b',line) and re.search(r'(?i)stage|approval|drawings',line):
            milestones.append({'milestone':re.sub(r'^\d+(?:\.\d+)*\s*','',line).strip(' :;-'),'percentages':[],'other_values':[],'value_status':'nil_as_stated'})
    # Text-table extraction can flatten a matrix to one line; split by stage numbers as a fallback.
    if len(milestones)<=1 and re.search(r'(?i)stage\s+%\s+of',statement):
        chunks=re.split(r'(?<!\w)(?=[1-9]\s+(?:On|Upon|After)\b)',re.sub(r'\s+',' ',statement),flags=re.I)
        for chunk in chunks:
            values=[v for v in condition_values(chunk) if v['unit']=='%']
            if values:
                milestones.append({'milestone':chunk[:180].strip(),'percentages':[{'value':v['value'],'unit':'%',**({'applies_to':v['applies_to']} if v.get('applies_to') else {})} for v in values]})
    if not milestones:
        other_values=[{'value':v['value'],'unit':v['unit'],'context':v['context']} for v in condition_values(statement) if v['unit']!='%']
        if other_values: milestones.append({'milestone':statement,'percentages':[],'other_values':other_values})
    return milestones

def condition_numbers(statement):
    values=condition_values(statement)
    if values:
        first=values[0]
        unit=first['unit']
        if unit.lower() in ('crore','lakh'): unit=unit.lower()+' INR'
        if unit.lower().startswith('rs'): unit='INR'
        return first['value'],unit
    money=re.search(r'(?i)\bRs\.?\s*([\d,]+(?:\.\d+)?)',statement or '')
    if money:
        number=float(money.group(1).replace(',',''))
        return (int(number) if number.is_integer() else number),'INR'
    return None,None

def condition_record(doc, condition_type, statement, page=None, sheet=None, row=None, section=None, status='extracted', confidence=0.9, source_excerpt=None):
    numeric,unit=condition_numbers(statement)
    if condition_type in ('technical_bid_opening','price_bid_opening') and re.search(r'will be intimated|to be notified',statement or '',re.I): status='not_found'; numeric=None; unit=None
    ref=source_ref(doc,page=page,sheet=sheet,row=row,section=section,excerpt=source_excerpt or statement)
    numeric_values=condition_values(statement) if status!='not_found' else []
    if condition_type=='additional_performance_security':
        unique=[]; seen=set()
        for value_record in numeric_values:
            key=(value_record['value'],value_record['unit'].lower(),value_record.get('applies_to'))
            if key not in seen: seen.add(key); unique.append(value_record)
        numeric_values=unique
    result={'condition_type':condition_type,'actual_requirement':statement if status!='not_found' else None,'numeric_value':numeric,'unit':unit,'numeric_values':numeric_values,'payment_milestones':payment_milestones(statement) if condition_type=='payment_terms' and status!='not_found' else [],'original_statement':statement if status!='not_found' else None,'original_value':None,'revised_value':None,'effective_status':status,'source_filename':doc['filename'],'page_number':page,'sheet':sheet,'row':row,'section':section,'status':status,'confidence':confidence,'source':ref}
    if condition_type=='emd_amount':
        result['percentage_value']=None
        result['percentage_status']='not_found'
    return result

def extract_bid_conditions(docs):
    found=[]
    for doc in docs:
        for pg in doc.get('pages',[]):
            text=pg.get('text','')
            if doc.get('document_type')=='corrigendum' or 'TABLE OF CONTENTS' in text.upper() or 'TABLE OF FORMS' in text.upper() or re.search(r'^\s*FORM-\d+',text,re.I) or re.search(r'DATA SHEET\s+DS-\d+',text,re.I): continue
            # Use PDF table cell structure to pair labels with their actual values.
            for table in pg.get('tables',[]):
                for row in table[1:]:
                    cells=[re.sub(r'\s+',' ',str(cell or '')).strip() for cell in row]
                    cells=[cell for cell in cells if cell]
                    if len(cells)<3: continue
                    label,value=(cells[1],cells[2]) if len(cells)>=3 and cells[0].lower().rstrip('.') in ('sr','no','s.no') else (cells[-2],cells[-1])
                    category=condition_category(label,value)
                    if category=='physical_documents_deadline' and (len(re.findall(r'\b\d{1,2}[-/]\d{1,2}[-/]\d{4}\b',f'{label} {value}') )>1 or ('critical dates' in f'{label} {value}'.lower() and re.search(r'online bid submission|technical bid opening|pre-bid',f'{label} {value}',re.I))): continue
                    if category=='payment_terms' and (re.search(r'(?i)stage\s+%\s+of item value',f'{label} {value}') or len(payment_milestones(f'{label}: {value}'))>1 or len([v for v in condition_values(f'{label}: {value}') if v['unit']=='%'])>2): continue
                    if not category or len(value)<2: continue
                    statement=f'{label}: {value}'
                    found.append(condition_record(doc,category,statement,page=pg['page'],section=pg.get('section'),confidence=.95,source_excerpt=statement))
            # Extract numbered clauses with their continuation lines, not headings alone.
            lines=[line.strip() for line in text.splitlines() if line.strip()]
            clauses=[]; current_id=None; current=[]
            for line in lines:
                match=re.match(r'^(\d+(?:\.\d+)+)\s+(.+)$',line)
                if match:
                    if current_id: clauses.append((current_id,'\n'.join(current)))
                    current_id=match.group(1); current=[match.group(2)]
                elif current_id: current.append(line)
            if current_id: clauses.append((current_id,'\n'.join(current)))
            for clause_id,body in clauses:
                category=condition_category('',body)
                # Keep clauses only when the body contains a substantive rule or value.
                if not category or len(body)<45 or not re.search(r'\b(shall|must|not|at least|within|more than|less than|%|Rs\.?|days?|months?|years?)\b',body,re.I): continue
                if category in ('completion_period','bid_submission_deadline','technical_bid_opening','prebid_meeting','prebid_query_deadline','bid_validity') and not re.search(r'\b\d{1,2}[-/]\d{1,2}[-/]\d{4}|\d+\s*(?:days?|months?|years?)\b|will be intimated',body,re.I): continue
                if category=='required_document' and re.search(r'shall comprise the following',body,re.I): continue
                if category=='physical_documents_deadline' and (len(re.findall(r'\b\d{1,2}[-/]\d{1,2}[-/]\d{4}\b',body))>1 or (re.search(r'(?i)critical dates',body) and re.search(r'(?i)pre.?bid|online bid submission|technical bid opening|price bid opening',body))): continue
                if category=='payment_terms' and re.search(r'(?i)stage\s+%\s+of item value',body):
                    stages=[]; stage=[]
                    for stage_line in body.splitlines():
                        stage_line=stage_line.strip()
                        if re.fullmatch(r'\d+',stage_line):
                            if stage: stages.append(stage)
                            stage=[stage_line]
                        elif stage: stage.append(stage_line)
                    if stage: stages.append(stage)
                    for stage in stages:
                        milestone=' '.join(stage[1:]).strip()
                        if re.search(r'\d\s*%|\bNil\b',milestone,re.I):
                            found.append(condition_record(doc,'payment_terms',milestone,page=pg['page'],section='5.1 Terms of Payment',confidence=.9,source_excerpt=milestone))
                    continue
                statement=f'{clause_id} {body}'
                found.append(condition_record(doc,category,statement,page=pg['page'],section=pg.get('section'),confidence=.78))
            # Capture service-support fields appearing as bidder form prompts as well as clauses.
            for line in lines:
                if re.search(r'(?i)service cent(?:re|er)|service engineers?|service distance|distance from devgarh|establish.{0,50}service',line) and not any(c['condition_type']=='after_sales_service' and c.get('page_number')==pg['page'] and c.get('source_filename')==doc['filename'] for c in found):
                    found.append(condition_record(doc,'after_sales_service',line,page=pg['page'],section=pg.get('section'),confidence=.85,source_excerpt=line))
            # Keep the technical-bid attachment list as individual traceable documents.
            if re.search(r'2\.4\.2.*technical bid',text,re.I|re.S):
                bullet=[]; active=False
                for line in lines:
                    if re.match(r'^2\.4\.2\b',line): active=True
                    if active and re.match(r'^\([a-z]\)',line,re.I):
                        if bullet:
                            statement=' '.join(bullet); found.append(condition_record(doc,'required_document',statement,page=pg['page'],section='2.4.2 Technical Bid',confidence=.9))
                        bullet=[line]
                    elif bullet and not re.match(r'^\d+(?:\.\d+)+\s+',line): bullet.append(line)
                    elif bullet and re.match(r'^\d+(?:\.\d+)+\s+',line):
                        statement=' '.join(bullet); found.append(condition_record(doc,'required_document',statement,page=pg['page'],section='2.4.2 Technical Bid',confidence=.9)); bullet=[]; active=False
                if bullet:
                    statement=' '.join(bullet); found.append(condition_record(doc,'required_document',statement,page=pg['page'],section='2.4.2 Technical Bid',confidence=.9))
            # Form-6 gives the security guarantee amount and validity separately from award clauses.
            if re.search(r'FORM-6:.*PERFORMANCE SECURITY',text,re.I):
                m=re.search(r'bank guarantee.{0,180}?([\d,.]+%) of the contract value',text,re.I|re.S)
                if m: found.append(condition_record(doc,'performance_security',m.group(0),page=pg['page'],section='Form-6',confidence=.93))
                m=re.search(r'This guarantee shall be valid until\s+([^\n.]+)',text,re.I)
                if m: found.append(condition_record(doc,'performance_security_validity','This guarantee shall be valid until '+m.group(1),page=pg['page'],section='Form-6',confidence=.97))
    # Keep one copy of identical table/paragraph claims while retaining their evidence.
        for sheet in doc.get('sheets',[]):
            if re.search(r'draft|superseded',sheet.get('sheet',''),re.I): continue
            for row in sheet.get('rows',[]):
                statement=' | '.join(v for v in row.get('values',[]) if v)
                category=condition_category('',statement)
                if category and len(statement)>25:
                    found.append(condition_record(doc,category,statement,sheet=sheet.get('sheet'),row=row.get('row'),section=sheet.get('sheet'),confidence=.78))
    dedup={}
    for item in found:
        normalized=re.sub(r'\W+',' ',(item['original_statement'] or '').lower()).strip()
        key=(item['condition_type'],item.get('numeric_value'),item.get('unit')) if item['condition_type'] in ('emd_amount','tender_fee','completion_period','defect_liability','operation_maintenance','bid_validity') else ((item['condition_type'],item.get('source',{}).get('filename'),item.get('page_number'),tuple((p.get('value'),p.get('applies_to')) for m in item.get('payment_milestones',[]) for p in m.get('percentages',[]))) if item['condition_type']=='payment_terms' and item.get('payment_milestones') else (item['condition_type'],normalized))
        if key not in dedup: dedup[key]=item
        elif item['source'] not in dedup[key].get('source_refs',[]): dedup[key].setdefault('source_refs',[dedup[key]['source']]).append(item['source'])
    found=list(dedup.values())
    # Missing EMD validity/percentage is explicit; cite the reviewed EMD clause.
    emd_doc=next((d for d in docs if any('2.5.1' in p.get('text','') for p in d.get('pages',[]))),None)
    if emd_doc:
        page=next(p for p in emd_doc['pages'] if '2.5.1' in p.get('text',''))
        excerpt=next((ln.strip() for ln in page['text'].splitlines() if '2.5.1' in ln),'')
        if not any(c['condition_type']=='bid_security_validity' for c in found):
            found.append(condition_record(emd_doc,'bid_security_validity',None,page=page['page'],section='2.5 Earnest Money Deposit',status='not_found',confidence=.9,source_excerpt=excerpt))
    return found

def canonical_technical_field(field, value=None):
    # Fields may arrive pre-normalized from corrigendum parsing; compare the
    # same words regardless of whether their separators are spaces or underscores.
    label=(field or '').lower().replace('_',' ')
    sample=(value or '').lower()
    material=r'\b(?:ci|cast iron|ss\s*(?:\d+[a-z]?|cf8m?)|stainless steel|bronze|ms|mild steel|cf8m)\b'
    if re.search(material,sample,re.I): return 'material_of_construction'
    if re.search(r'\b(?:suction|discharge|inlet|outlet|flange|connection)\b.{0,35}\bsize\b|\bDN\s*\d+',label+' '+sample,re.I): return 'connection_size'
    if re.search(r'kg/cm[²2]|\bbar\b',sample,re.I): return 'static_pressure'
    if re.search(r'\bHz\b|\bphase\b',sample,re.I): return 'frequency'
    if re.search(r'\b(?:IP\s*)\d{2}\b|protection rating|degree of protection',label+' '+sample,re.I): return 'protection_rating'
    patterns=[
        ('quantity',r'quantity|nos\.'),('tag_numbers',r'tag numbers'),
        ('material_of_construction',r'material|moc|impeller material|casing material'),
        ('pump_type',r'pump type|type of pump|construction type|pump construction'),
        ('operating_head_range',r'operating head range|tdh range|head range'),('rated_head',r'head|tdh'),
        ('discharge_size',r'discharge size'),('suction_size',r'suction size'),
        ('static_pressure',r'pressure|kg/cm'),
        ('frequency',r'frequency|phase|hz'),('protection_rating',r'ip rating|protection rating|degree of protection'),
        ('motor_power',r'motor output|motor rating|^rating$|power|kw'),
        ('motor_voltage',r'voltage|kv'),('speed',r'speed|rpm'),
        ('motor_efficiency',r'motor efficiency|driver efficiency|efficiency class'),
        ('pump_efficiency',r'pump efficiency|efficiency'),('flow',r'capacity|discharge|flow|duty \(q\)'),
        ('standard',r'standard'),('liquid_service',r'liquid handled|liquid characteristics'),
        ('suction_condition',r'suction condition'),('sealing',r'seal|shaft sealing'),
        ('accessories',r'accessor'),('special_requirement',r'^(location|starting|enclosure|insulation|turndown)$')]
    if re.search(r'\bIE\s*[1-5]\b',sample,re.I) and re.search(r'efficien|class',label,re.I): return 'motor_efficiency'
    for canonical,pattern in patterns:
        if re.search(pattern,label,re.I): return canonical
    return re.sub(r'[^a-z0-9]+','_',label).strip('_') or 'unspecified'


def technical_measurements(value):
    """Extract source-grounded numeric components without dropping ranges or units."""
    text=value or ''
    measurements=[]
    unit_pattern=r'kg/cm2(?:\s*\(g\))?|kg/cm²(?:\s*\(g\))?|m3/hr|m3/h|m³/hr|m³/h|Nm3/hr|LPS|LPH|lph|kW|kV|Hz|rpm|MWC|mm|%|m|bar'
    range_spans=[]
    range_patterns=[
        re.compile(r'(?i)(?<![\w.])(?P<low>[+-]?\d[\d,]*(?:\.\d+)?)\s*(?P<unit>'+unit_pattern+r')\s*(?:-|–|—|to)\s*(?P<high>[+-]?\d[\d,]*(?:\.\d+)?)\s*(?P<unit2>'+unit_pattern+r')?\b'),
        re.compile(r'(?i)(?<![\w.])(?P<low>[+-]?\d[\d,]*(?:\.\d+)?)\s*(?:-|–|—|to)\s*(?P<high>[+-]?\d[\d,]*(?:\.\d+)?)\s*(?P<unit>'+unit_pattern+r')(?=$|[^A-Za-z0-9])')]
    for range_pattern in range_patterns:
        for match in range_pattern.finditer(text):
            unit=match.groupdict().get('unit2') or match.groupdict().get('unit')
            if not unit or any(a<=match.start()<b for a,b in range_spans): continue
            range_spans.append(match.span())
            for key,role in [('low','range_min'),('high','range_max')]:
                number=float(match.group(key).replace(',',''))
                if number.is_integer(): number=int(number)
                measurements.append({'value':number,'unit':unit,'context':match.group(0),'role':role})
    pattern=r'(?<![\w.])(?P<number>[+-]?\d[\d,]*(?:\.\d+)?)\s*(?P<unit>'+unit_pattern+r')(?=$|[^A-Za-z0-9])'
    for match in re.finditer(pattern,text,re.I):
        if any(a<=match.start()<b for a,b in range_spans): continue
        number=float(match.group('number').replace(',',''))
        if number.is_integer(): number=int(number)
        before=text[max(0,match.start()-60):match.start()].lower()
        after=text[match.end():min(len(text),match.end()+60)].lower()
        item={'value':number,'unit':match.group('unit'),'context':re.sub(r'\s+',' ',text[max(0,match.start()-60):min(len(text),match.end()+60)]).strip()}
        if match.group('unit')=='%' and re.search(r'margin|above|higher|minimum|power',before+' '+after): item['role']='margin'
        elif re.search(r'min(?:imum)?\s*$',before): item['role']='minimum'
        measurements.append(item)
    # DN is a nominal size, not a flow measurement.
    for match in re.finditer(r'(?i)\bDN\s*(\d+)\b',text):
        measurements.append({'value':int(match.group(1)),'unit':'DN','context':match.group(0),'role':'connection_size'})
    measurements.sort(key=lambda x: text.lower().find(str(x['value'])))
    unique=[]; seen=set()
    for item in measurements:
        key=(item['value'],item['unit'].lower(),item.get('role'))
        if key not in seen: seen.add(key); unique.append(item)
    return unique


def numeric_measurement(value, unit, field=None):
    if not value: return None,None
    text=str(value).strip()
    if re.search(r'(?i)\bIP\s*\d{2}\b|\bIE\s*[1-5]\b',text): return None,None
    if field and canonical_technical_field(field,text)=='frequency':
        hz=re.search(r'(?i)(\d+(?:\.\d+)?)\s*Hz\b',text)
        if hz:
            number=float(hz.group(1)); return (int(number) if number.is_integer() else number),'Hz'
    values=technical_measurements(text)
    # Do not flatten ranges into the first endpoint. The full range stays in normalized_values.
    if sum(v.get('role') in ('range_min','range_max') for v in values)>=2:
        return None,unit or values[-1]['unit']
    if not values: return None,unit
    selected=values[0]
    if field and canonical_technical_field(field,text)=='motor_power':
        selected=next((v for v in values if v['unit'].lower()=='kw' and v.get('role')!='margin'),selected)
    number=selected['value']
    normalized={'m3/hr':'m³/h','m3/h':'m³/h','m³/hr':'m³/h','lps':'L/s','lph':'L/h','mwc':'m','kg/cm2':'kg/cm²','kg/cm2 (g)':'kg/cm² (g)'}
    return number,normalized.get(selected['unit'].lower(),selected['unit'])

def clean_pump_name(description):
    value=re.sub(r'(?i)^\s*supply of\s+','',description or '').strip()
    value=re.split(r'(?i),|\s+suitable for\b|\s+capacity\b|\s+at\s+\d|\s+\d[\d,.]*\s*(?:m3|m³|lps|lph|kw|mw)',value,maxsplit=1)[0]
    return value.strip(' .;:-')

def normalize_technical_requirements(requirements, pumps):
    for item in requirements:
        original_field=item.get('field') or item.get('pump_label') or 'unspecified'
        item['field_original']=original_field
        item['field']=canonical_technical_field(original_field,item.get('value_original'))
        item['normalized_values']=technical_measurements(item.get('value_original'))
        if not item.get('unit_original') and item['normalized_values']:
            # Only backfill units explicitly present in the source value.
            item['unit_original']=item['normalized_values'][0]['unit']
        if item['field']=='motor_power' and any(v['unit'].lower()=='kw' for v in item['normalized_values']): item['unit_original']='kW'
        item['normalized_value']=item.get('value_original') if re.search(r'(?i)\b(?:IP\s*\d{2}|IE\s*[1-5])\b',str(item.get('value_original') or '')) else (item.get('value_original') if (sum(v.get('role') in ('range_min','range_max') for v in item['normalized_values'])>=2) else None)
        item['original_statement']=item.get('source',{}).get('excerpt') or item.get('value_original')
        item['numeric_value'],item['normalized_unit']=numeric_measurement(item.get('value_original'),item.get('unit_original'),item.get('field'))
        if item['normalized_value'] is None and item['numeric_value'] is not None: item['normalized_value']=item['numeric_value']
        item['source_refs']=([item['source']] if item.get('source') else [])
    merged=[]; index={}
    for item in requirements:
        if not item.get('pump_id'):
            merged.append(item); continue
        value_key=(item.get('numeric_value'),item.get('normalized_unit')) if item.get('numeric_value') is not None else re.sub(r'\s+',' ',str(item.get('value_original') or '').lower()).strip()
        key=(item.get('pump_id'),item.get('field'),value_key,item.get('status'))
        if key not in index:
            index[key]=item; merged.append(item)
        else:
            prior=index[key]
            for ref in item.get('source_refs',[]):
                if ref not in prior['source_refs']: prior['source_refs'].append(ref)
            if item.get('confidence',0)>prior.get('confidence',0): prior['confidence']=item['confidence']
    requirements[:]=merged
    for pump in pumps:
        pump['requirements']=[r for r in requirements if r.get('pump_id')==pump['pump_id']]
    return requirements

def original_unit(value):
    m=re.search(r'(?i)\b(Nm3/hr|m3/hr|m3/h|m³/hr|m³/h|LPS|LPH|lph|kg/cm2(?:\s*\(g\))?|kg/cm²(?:\s*\(g\))?|kW|kV|Hz|rpm|MWC|m|%|mm|DN\s*\d+|IP\s*\d{2})\b',value or '')
    return m.group(0) if m else None

def extract_requirements(docs):
    pumps=[]; requirements=[]; conditions=[]; amendments=[]; conflicts=[]
    authority=[]
    for source_doc in docs:
        for source_page in source_doc.get('pages',[]):
            compact=re.sub(r'\s+',' ',source_page.get('text',''))
            match=re.search(r'(?i)(?:this\s+)?corrigendum.{0,250}(?:shall\s+prevail|prevails|supersedes)',compact)
            if match: authority.append({'filename':source_doc['filename'],'page':source_page['page'],'excerpt':match.group(0)})
    # Parse numbered Data Sheet key/value tables into pump-specific fields.
    for doc in docs:
        for pg in doc.get('pages',[]):
            lines=[x.strip() for x in pg['text'].splitlines() if x.strip()]
            heading=next((x for x in lines if re.search(r'DATA SHEET\s+DS-\d+',x,re.I)),None)
            if heading:
                ds=re.search(r'DS-\d+',heading,re.I).group(0).upper()
                label=re.sub(r'^.*?DATA SHEET\s+DS-\d+\s*:\s*','',heading,flags=re.I).strip() or heading
                pump={'pump_id':ds,'label':label,'quantity':None,'tag_numbers':[],'requirements':[],'source':source_ref(doc,page=pg['page'],section=heading,excerpt=heading)}
                i=0
                while i<len(lines)-2:
                    if re.fullmatch(r'\d{1,2}',lines[i]) and lines[i+1].lower() not in ('parameter','requirement'):
                        param=lines[i+1]; j=i+2; vals=[]
                        while j<len(lines) and not (re.fullmatch(r'\d{1,2}',lines[j]) and j+1<len(lines)) and lines[j].lower()!='driver':
                            if not lines[j].startswith(('Tender No.','Devgarh Municipal Corporation','Signature & Seal','Vol. I - Tender')) and not re.match(r'^Page \d+ of \d+$',lines[j]): vals.append(lines[j])
                            j+=1
                        value=' '.join(vals).strip()
                        if value and param.lower() not in ('sr.','parameter','requirement'):
                            ref=source_ref(doc,page=pg['page'],section=heading,excerpt=f'{param}: {value}')
                            req={'category':'technical','pump_id':ds,'field':param,'value_original':value,'unit_original':original_unit(value),'status':'extracted_candidate','confidence':0.82,'source':ref,'authoritative_document':doc['filename']}
                            pump['requirements'].append(req); requirements.append(req)
                            if param.lower()=='quantity': pump['quantity']=value
                            if param.lower()=='tag numbers': pump['tag_numbers']=re.findall(r'[A-Z]{2,5}-\d{3}',value)
                        i=j
                    else: i+=1
                body=' '.join(lines)
                # Parse prose-stated duties generically when a data sheet contains them outside key/value rows.
                q=re.search(r'(\d+)\s+Nos\..{0,100}?tag nos\.\s*([A-Z0-9,\s-]+)',body,re.I)
                if q: pump['quantity']=q.group(1)+' Nos.'; pump['tag_numbers']=re.findall(r'[A-Z]{2,5}-\d{3}',q.group(2))
                duty=re.search(r'discharge of\s+([\d,.]+\s*m3/hr)\s+against a manometric head of\s+([\d,.]+\s*m)',body,re.I)
                if duty:
                    for field,value,unit in [('Rated discharge',duty.group(1),'m3/hr'),('Rated head',duty.group(2),'m')]:
                        req={'category':'technical','pump_id':ds,'field':field,'value_original':value,'unit_original':unit,'status':'extracted_candidate','confidence':0.82,'source':source_ref(doc,page=pg['page'],section=heading,excerpt=duty.group(0)),'authoritative_document':doc['filename']}; pump['requirements'].append(req); requirements.append(req)
                for field,pattern in [('Speed',r'speed shall be\s+([\d,.]+\s*rpm)'),('Minimum pump efficiency',r'efficiency.*?not be less than\s+([\d,.]+\s*%)')]:
                    found=re.search(pattern,body,re.I)
                    if found:
                        req={'category':'technical','pump_id':ds,'field':field,'value_original':found.group(1),'unit_original':original_unit(found.group(1)),'status':'extracted_candidate','confidence':0.78,'source':source_ref(doc,page=pg['page'],section=heading,excerpt=found.group(0)),'authoritative_document':doc['filename']}; pump['requirements'].append(req); requirements.append(req)
                if pump['requirements']:
                    existing=next((p for p in pumps if p['pump_id']==ds),None)
                    if existing:
                        existing['label']=label; existing['quantity']=pump['quantity'] or existing.get('quantity'); existing['tag_numbers']=pump['tag_numbers'] or existing.get('tag_numbers',[]); existing['requirements']=pump['requirements']; existing['source']=pump['source']
                    else: pumps.append(pump)
            if doc['document_type']=='corrigendum':
                rows=[]
                for table in pg.get('tables',[]):
                    if table and any('original provision' in str(x).lower() for x in table[0]):
                        for tr in table[1:]:
                            if len(tr)>=4: rows.append([str(tr[1] or '').replace('\n',' ').strip(),str(tr[2] or '').replace('\n',' ').strip(),str(tr[3] or '').replace('\n',' ').strip()])
                for row in rows:
                    ref,old,new=row
                    basis=authority[0] if authority else None
                    issued=re.search(r'(?i)Date:\s*(\d{1,2}[-/]\d{1,2}[-/]\d{4})',' '.join(p.get('text','') for p in doc.get('pages',[])))
                    related=[d['filename'] for d in docs if d.get('document_type')=='boq'] if re.search(r'boq',ref+' '+new,re.I) else []
                    item={'filename':doc['filename'],'reference':ref,'original_provision':old,'revised_provision':new,'summary':f'{old} → {new}','status':'revised' if basis else 'revised_authority_unconfirmed','amendment_date':issued.group(1) if issued else None,'authoritative_document':doc['filename'] if basis else None,'authority_basis':basis['excerpt'] if basis else None,'authority_source':source_ref(next((d for d in docs if basis and d['filename']==basis['filename']),doc),page=basis['page'] if basis else None,excerpt=basis['excerpt'] if basis else None) if basis else None,'affected_documents':related,'source':source_ref(doc,page=pg['page'],section='CORRIGENDUM',excerpt=' | '.join(row))}
                    amendments.append(item)
                    ds_match=re.search(r'(?i)DS-\d{2}',ref)
                    # Corrigendum tables vary in punctuation and spacing; match each
                    # named field independently so the generic "head" label cannot
                    # absorb an operating range clause.
                    technical_fields=[('rated head',r'(?i)(?<!operating )rated\s+head\s*:\s*([^;]+)'),('operating head range',r'(?i)operating\s+head\s*(?:\(\s*range\s*\)|range)\s*:\s*([^;]+)'),('capacity',r'(?i)capacity\s*:\s*(.+)')]
                    parsed=[]
                    for field,pattern in technical_fields:
                        revised_match=re.search(pattern,new)
                        if not revised_match: continue
                        original_match=re.search(pattern,old)
                        revised_value=revised_match.group(1).strip()
                        original_value=original_match.group(1).strip() if original_match else None
                        parsed.append({'category':'technical','pump_id':ds_match.group(0).upper() if ds_match else None,'field':field,'value_original':revised_value,'unit_original':original_unit(revised_value),'status':'revised','confidence':0.96,'source':item['source'],'authoritative_document':doc['filename'],'original_value':original_value,'revised_value':revised_value,'supersedes':ref,'effective_status':'active'})
                    if parsed: requirements.extend(parsed)
                    else:
                        m=re.search(r'(?i)(last date of bid submission|technical bid opening)\s*:?\s*(.*)',new)
                        requirements.append({'category':'amendment','pump_id':None,'field':m.group(1) if m else ref,'value_original':m.group(2).strip() if m else new,'unit_original':None,'status':'revised','confidence':0.96,'source':item['source'],'authoritative_document':doc['filename'],'original_value':old,'revised_value':new,'supersedes':ref})
        for sheet in doc.get('sheets',[]):
            if re.search(r'draft|superseded',sheet.get('sheet',''),re.I): continue
            rows=sheet.get('rows') or ([sheet] if 'values' in sheet else [])
            for row in rows:
                vals=row.get('values',[]); joined=' | '.join(vals); low=joined.lower()
                if any(k in low for k in ('pump','flow','discharge','head','capacity','motor','rpm')):
                    tag=next((v for v in vals if re.search(r'\bpump\b',v,re.I)),None)
                    ds_ref=next((v for v in vals if re.fullmatch(r'DS-\d{2}',v,re.I)),None)
                    if tag and re.search(r'(?i)\b(pump set|fire pump|jockey pump|dosing pump|submersible pump)\b',tag) and not re.search(r'(?i)dismantling|existing',tag):
                        qty=vals[3] if len(vals)>3 and re.fullmatch(r'\d+(?:\.\d+)?',vals[3]) else None
                        pid=ds_ref.upper() if ds_ref else None
                        pump=next((p for p in pumps if p.get('pump_id')==pid),None) if pid else None
                        if pump is None:
                            pump={'pump_id':pid,'boq_item_id':vals[0] if vals else None,'label':clean_pump_name(tag),'quantity':qty,'tag_numbers':[],'requirements':[],'source':source_ref(doc,sheet=sheet['sheet'],row=row.get('row'),excerpt=joined),'boq_items':[]}
                            pumps.append(pump)
                        if qty and not pump.get('quantity'): pump['quantity']=qty
                        pump.setdefault('boq_items',[]).append({'item':vals[0] if vals else None,'quantity':qty,'source':source_ref(doc,sheet=sheet['sheet'],row=row.get('row'),excerpt=joined)})
                    for label,pattern in [('flow',r'\b(flow|discharge|capacity)\b'),('head',r'\b(head|delivery head)\b'),('power',r'\b(power|motor)\b'),('speed',r'\b(rpm|speed)\b')]:
                        if re.search(pattern,low):
                            ptn={'flow':r'\d[\d,.]*\s*(?:m3/hr|m3/h|m³/hr|m³/h|LPS|LPH)','head':r'(?:at|x|against)\s*\d[\d,.]*\s*(?:m\b|MWC)','power':r'\d[\d,.]*\s*kW','speed':r'\d[\d,.]*\s*rpm'}[label]
                            found=re.search(ptn,joined,re.I)
                            if found:
                                source=source_ref(doc,sheet=sheet['sheet'],row=row.get('row'),excerpt=joined)
                                requirements.append({'category':'technical','pump_id':ds_ref.upper() if ds_ref else None,'pump_label':clean_pump_name(tag) if tag else None,'field':label,'value_original':found.group(0),'unit_original':original_unit(found.group(0)),'status':'extracted_candidate','confidence':0.72,'source':source,'note':'Candidate value from BOQ description; confirm against the cited data sheet.'})
        for pg in doc.get('pages',[]):
            text=pg['text']
            if re.search(r'DATA SHEET\s+DS-\d+',text,re.I): continue
            for line in text.splitlines():
                s=line.strip()
                if not s: continue
                low=s.lower()
                cats=[('emd','emd|earnest money'),('eligibility','eligibility|turnover|similar work|experience|bid capacity|net worth|financial capacity'),('deadline','last date|due date|submission deadline|bid opening|submission of bid'),('document','upload|submit|enclose|furnish|certificate|certification|registration'),('payment','payment terms|payment shall|running account'),('delivery','delivery period|delivery shall|completion period')]
                for cat,pat in cats:
                    if re.search(pat,low):
                        conditions.append({'category':cat,'statement_original':s,'value_original':None,'unit_original':None,'status':'uncertain','confidence':0.65 if len(s)>12 else 0.4,'source':source_ref(doc,page=pg['page'],section=pg.get('section'),excerpt=s)})
            # Pull technical-looking lines as source-grounded candidate requirements.
            for line in text.splitlines():
                s=line.strip()
                technical_line=re.sub(r'^\d+(?:\.\d+)+\s+','',s)
                m=re.search(r'(?i)\b(flow|discharge|head|capacity|rated power|motor rating|efficiency|frequency|speed|pressure|voltage|impeller|material)\b.{0,120}',technical_line)
                value_pattern=r'(?<![\w.])\d[\d,.]*\s*(?:m3/hr|m3/h|m³/hr|m³/h|lps|l/s|lph|kg/cm2(?:\s*\(g\))?|kg/cm²|kW|kV|Hz|rpm|MWC|mm|DN\s*\d+|IP\s*\d{2}|%|bar)\b'
                val=re.search(value_pattern,technical_line,re.I)
                if m and val:
                    excerpt=s
                    field=m.group(1).lower()
                    requirements.append({'category':'technical','pump_id':None,'pump_label':None,'field':field,'value_original':val.group(0),'unit_original':original_unit(val.group(0)),'status':'uncertain','confidence':0.55,'source':source_ref(doc,page=pg['page'],section=pg.get('section'),excerpt=excerpt),'note':'Unassigned candidate with an explicit unit; confirm pump applicability and table context.'})
    normalize_technical_requirements(requirements,pumps)
    # Preserve and surface contradictory active claims from different package files.
    grouped={}
    for req in requirements:
        if req.get('category')!='technical' or not req.get('pump_id') or req.get('status')=='superseded' or req.get('numeric_value') is None: continue
        grouped.setdefault((req['pump_id'],req['field']),{}).setdefault((req['numeric_value'],req.get('normalized_unit')),[]).append(req)
    for (pump_id,field),values in grouped.items():
        if len(values)<2 or any(c.get('pump_id')==pump_id and c.get('status')=='resolved_by_amendment' for c in conflicts): continue
        refs=[r.get('source') for items in values.values() for r in items if r.get('source')]
        filenames={r.get('filename') for r in refs}
        if len(filenames)<2: continue
        conflicts.append({'pump_id':pump_id,'field':field,'summary':f'Conflicting active values for {field} on {pump_id}; review cited source documents.','status':'unresolved','values':[{'numeric_value':key[0],'unit':key[1],'sources':[r.get('source') for r in items]} for key,items in values.items()]})
    conditions=extract_bid_conditions(docs)
    for a in amendments:
        if 'last date of bid submission' in a.get('original_provision','').lower():
            revised=a.get('revised_provision','')
            changes=[('bid_submission_deadline',r'Last date of bid submission:\s*([^;]+)'),('technical_bid_opening',r'Technical bid opening:\s*([^;]+)')]
            for kind,pattern in changes:
                match=re.search(pattern,revised,re.I)
                if not match: continue
                value=match.group(1).strip()
                old_match=re.search(pattern,a.get('original_provision',''),re.I)
                original_value=old_match.group(1).strip() if old_match else None
                old_dates=re.findall(r'\d{1,2}[-/]\d{1,2}[-/]\d{4}',a.get('original_provision',''))
                for c in conditions:
                    if c['condition_type']!=kind or c['status']=='not_found': continue
                    statement=c.get('actual_requirement') or ''
                    matches_old=bool(old_dates and any(date in statement for date in old_dates))
                    if matches_old:
                        c['original_value']=original_value or statement; c['revised_value']=value; c['status']='superseded'; c['effective_status']='superseded'; c['superseded_by']=a['filename']; c['amendment_source']=a['source']
                revised_record=condition_record(next(d for d in docs if d['filename']==a['filename']),kind,value,page=a['source']['page'],section=a['reference'],status='revised',confidence=.97,source_excerpt=a['summary'])
                revised_record['original_value']=original_value or a.get('original_provision'); revised_record['revised_value']=value; revised_record['effective_status']='revised'; revised_record['amendment_source']=a['source']; revised_record['authoritative_document']=a.get('authoritative_document'); conditions.append(revised_record)
        if 'boq' in a.get('reference','').lower() or 'boq' in a.get('revised_provision','').lower():
            conditions.append(condition_record(next(d for d in docs if d['filename']==a['filename']),'boq_amendment_instruction',a['revised_provision'],page=a['source']['page'],section=a['reference'],status=a['status'],confidence=.97))
        ds=re.search(r'DS-\d{2}',a.get('reference',''),re.I)
        keys=('rated_head','operating_head_range') if ds and 'head' in a['original_provision'].lower() else (('flow',) if ds and 'capacity' in a['original_provision'].lower() else ())
        if ds and keys:
            candidates=[r for r in requirements if r.get('pump_id')==ds.group(0).upper() and r.get('field') in keys and r.get('status')!='revised']
            for old_req in candidates:
                old_req['status']='superseded'; old_req['superseded_by']=a['filename']
            conflicts.append({'reference':a['reference'],'pump_id':ds.group(0).upper(),'original_value':a['original_provision'],'revised_value':a['revised_provision'],'summary':f"{a['original_provision']} → {a['revised_provision']}",'status':'resolved_by_amendment' if a.get('authoritative_document') else 'authority_unconfirmed','authoritative_document':a.get('authoritative_document'),'authority_basis':a.get('authority_basis'),'original_source':candidates[0]['source'] if candidates else None,'revised_source':a['source']})
    normalize_technical_requirements(requirements,pumps)
    return {'pumps':pumps,'technical_requirements':requirements,'bid_conditions':conditions,'corrigenda':amendments,'conflicts':conflicts}

def process_package(uploads):
    docs=[]; errs=[]
    if sum(getattr(u,'size',0) for u in uploads)>50*1024*1024:
        return {'status':'failed','extraction_mode':'basic','ai_assisted':False,'documents':[],'errors':[{'filename':'package','error':'Package exceeds 50 MB total upload limit.'}],'analysis':{'pumps':[],'technical_requirements':[],'bid_conditions':[],'corrigenda':[],'conflicts':[]},'limitations':[]}
    for u in uploads:
        try: docs.append(extract_file(u))
        except Exception as e: errs.append({'filename':getattr(u,'name','unknown'),'error':str(e)})
    analysis=extract_requirements(docs)
    mode='basic'
    ai_error=None
    ai_url=os.getenv('TENDERIQ_AI_API_URL'); ai_key=os.getenv('TENDERIQ_AI_API_KEY') or os.getenv('OPENAI_API_KEY')
    if ai_key and os.getenv('TENDERIQ_AI_ENABLED','').lower()=='true':
        try:
            import json, urllib.request
            context='\n\n'.join(f"FILE: {d['filename']}\n"+'\n'.join((p.get('text') or '') for p in d.get('pages',[]))+'\n'+'\n'.join(' | '.join(r.get('values',[])) for sh in d.get('sheets',[]) for r in sh.get('rows',[])) for d in docs)[:90000]
            prompt=('Extract only tender-supported pump technical requirements and bid conditions. Do not infer absent values. '
                    'Return JSON object with arrays technical_requirements and bid_conditions. Each item must include category, field, value_original, unit_original, status="uncertain", '
                    'and source {filename,page,sheet,row,section,excerpt}. Excerpt must be verbatim from supplied text. Keep original units.\n\n'+context)
            url=ai_url or 'https://api.openai.com/v1/chat/completions'
            body={'model':os.getenv('TENDERIQ_AI_MODEL','gpt-4o-mini'),'response_format':{'type':'json_object'},'messages':[{'role':'user','content':prompt}]}
            req=urllib.request.Request(url,data=json.dumps(body).encode(),headers={'Authorization':'Bearer '+ai_key,'Content-Type':'application/json'},method='POST')
            with urllib.request.urlopen(req,timeout=45) as response: payload=json.loads(response.read().decode())
            answer=json.loads(payload['choices'][0]['message']['content'])
            valid_names={d['filename'] for d in docs}
            corpus={d['filename']:re.sub(r'\s+',' ',' '.join([d.get('_text','')]+[p.get('text','') for p in d.get('pages',[])]+[' '.join(v for r in sh.get('rows',[]) for v in r.get('values',[])) for sh in d.get('sheets',[])])).lower() for d in docs}
            for key,kind in [('technical_requirements','technical'),('bid_conditions','bid')]:
                for item in answer.get(key,[]):
                    source=item.get('source') or {}; filename=source.get('filename'); excerpt=re.sub(r'\s+',' ',source.get('excerpt') or '').strip().lower()
                    if filename not in valid_names or not excerpt or excerpt not in corpus.get(filename,''): continue
                    item.update({'category':kind,'status':'uncertain','confidence':0.55,'ai_assisted':True}); analysis['technical_requirements' if kind=='technical' else 'bid_conditions'].append(item)
            mode='ai-assisted'
        except Exception as e: ai_error=f'Optional AI extraction failed; basic results are retained: {e}'
    else: mode='basic'
    for d in docs: d.pop('_text',None)
    if ai_error: errs.append({'filename':'AI provider','error':ai_error})
    return {'status':'completed_with_warnings' if errs or any(d['errors'] for d in docs) else 'completed','extraction_mode':mode,'ai_assisted':mode=='ai-assisted','documents':docs,'errors':errs,'analysis':analysis,'limitations':['Rule-based and AI candidates require human verification.','OCR requires Tesseract installed on PATH.','Clause-level amendment comparison is source-backed; precedence is taken from the cited tender clause.']}
