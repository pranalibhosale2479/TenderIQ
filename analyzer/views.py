import csv, io, json, mimetypes, re
from pathlib import Path
from django.conf import settings
from django.http import HttpResponse, JsonResponse, FileResponse
from django.shortcuts import render
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.response import Response
from .models import TenderPackage
from .extraction import process_package

def frontend(request):
    return render(request, 'index.html')

@api_view(['GET'])
def health(request): return Response({'status':'ok','service':'TenderIQ','ai_assisted':False})

def source_document(request, document_id):
    if not re.fullmatch(r'[a-f0-9]{32}', document_id): return HttpResponse(status=404)
    matches=list((Path(settings.MEDIA_ROOT)/'source'/document_id).glob('*'))
    if not matches or not matches[0].is_file(): return HttpResponse(status=404)
    path=matches[0]
    response=FileResponse(path.open('rb'),content_type=mimetypes.guess_type(path.name)[0] or 'application/octet-stream')
    response['X-Content-Type-Options']='nosniff'
    return response

@api_view(['POST'])
@parser_classes([MultiPartParser, FormParser])
def upload_package(request):
    files=request.FILES.getlist('files')
    if not files: return Response({'error':'Upload at least one file in the files field.'},status=400)
    if len(files)>30: return Response({'error':'Maximum 30 files per package.'},status=400)
    if sum(f.size for f in files)>50*1024*1024: return Response({'error':'Package exceeds 50 MB total upload limit.'},status=400)
    result=process_package(files)
    package=TenderPackage.objects.create(status=result['status'],result=result)
    return Response({'id':package.id,'created_at':package.created_at.isoformat(),'result':result},status=201)

@api_view(['GET'])
def package_detail(request,package_id):
    try: p=TenderPackage.objects.get(pk=package_id)
    except TenderPackage.DoesNotExist: return Response({'error':'Package not found'},status=404)
    export=request.query_params.get('export')
    if export=='csv':
        out=io.StringIO(); w=csv.writer(out); w.writerow(['kind','category','pump','field','value','unit','numeric_values','payment_milestones','status','confidence','filename','page','sheet','row','section','excerpt'])
        a=p.result.get('analysis',{})
        for pump in a.get('pumps',[]):
            s=pump.get('source') or {}; w.writerow(['pump',pump.get('pump_id'),pump.get('label'),'',pump.get('quantity'),'','','','','',s.get('filename'),s.get('page'),s.get('sheet'),s.get('row'),s.get('section'),s.get('excerpt')])
        for r in a.get('technical_requirements',[]):
            s=r.get('source') or {}; w.writerow(['technical',r.get('category'),r.get('pump_label'),r.get('field'),r.get('value_original'),r.get('unit_original'),'','',r.get('status'),r.get('confidence'),s.get('filename'),s.get('page'),s.get('sheet'),s.get('row'),s.get('section'),s.get('excerpt')])
        for r in a.get('bid_conditions',[]):
            s=r.get('source') or {}; w.writerow(['condition',r.get('condition_type'),'',r.get('actual_requirement') or r.get('original_statement'),r.get('numeric_value'),r.get('unit'),json.dumps(r.get('numeric_values',[]),ensure_ascii=False),json.dumps(r.get('payment_milestones',[]),ensure_ascii=False),r.get('status'),r.get('confidence'),s.get('filename'),s.get('page'),s.get('sheet'),s.get('row'),s.get('section'),s.get('excerpt')])
        for r in a.get('corrigenda',[]):
            s=r.get('source') or {}; w.writerow(['corrigendum',r.get('reference'),'',r.get('original_provision'),r.get('revised_provision'),'','','',r.get('status'),'',s.get('filename'),s.get('page'),s.get('sheet'),s.get('row'),s.get('section'),s.get('excerpt')])
        response=HttpResponse(out.getvalue(),content_type='text/csv'); response['Content-Disposition']=f'attachment; filename=tenderiq-package-{p.id}.csv'; return response
    if export=='json':
        response=HttpResponse(json.dumps({'id':p.id,'created_at':p.created_at.isoformat(),'status':p.status,'result':p.result},ensure_ascii=False,indent=2),content_type='application/json; charset=utf-8')
        response['Content-Disposition']=f'attachment; filename=tenderiq-package-{p.id}.json'; return response
    return Response({'id':p.id,'created_at':p.created_at.isoformat(),'status':p.status,'result':p.result})
