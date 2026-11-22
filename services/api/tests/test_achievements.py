import io
import zipfile
from uuid import UUID
import pytest
from PIL import Image
from app.core.config import get_settings
from app.models.evidence import Artifact
from sqlalchemy import select
from conftest import register
from test_work import create_task, create_project

@pytest.fixture(autouse=True)
def private_files(tmp_path,monkeypatch):
    monkeypatch.setattr(get_settings(),'upload_root',tmp_path)

def create(client,**kwargs):
    r=client.post('/api/achievements',json={'title':'真实交付','description':'我的实际工作',**kwargs})
    assert r.status_code==201,r.text
    return r.json()

def test_crud_links_confirmation_dashboard(client):
    register(client)
    p=create_project(client)
    t1=create_task(client,project_id=p['id'],status='done')
    t2=create_task(client,project_id=p['id'])
    a=create(client,project_id=p['id'],task_ids=[t1['id'],t2['id']],tags=['沟通','分析'])
    url='/api/achievements/'+a['id']
    assert len(a['tasks'])==2 and a['project']['id']==p['id']
    assert client.get('/api/dashboard').json()['counts']['achievements']==0
    body={'title':'修订成果','project_id':p['id'],'task_ids':[t1['id'],t2['id']],'tags':['沟通'],'status':'confirmed'}
    r=client.patch(url,json=body)
    assert r.status_code==200,r.text
    assert r.json()['confirmed_at'] and r.json()['confirmed_by']
    assert client.get('/api/dashboard').json()['achievements'][0]['id']==a['id']
    assert client.get('/api/achievements',params={'q':'修订','tag':'沟通','project_id':p['id'],'task_id':t2['id']}).json()['total']==1
    body['status']='archived'
    assert client.patch(url,json=body).json()['status']=='archived'
    assert client.get('/api/dashboard').json()['counts']['achievements']==0
    assert client.get('/api/achievements',params={'status':'archived'}).json()['total']==1
    assert client.delete(url).status_code==204
    assert client.get(url).status_code==404
    assert client.get('/api/tasks/'+t1['id']).status_code==200

def content(kind):
    if kind=='png':
        f=io.BytesIO();Image.new('RGB',(10,10),'green').save(f,'PNG');return f.getvalue()
    if kind=='pdf':return b'%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF'
    f=io.BytesIO()
    with zipfile.ZipFile(f,'w') as z:
        z.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        z.writestr('word/document.xml' if kind=='docx' else 'xl/workbook.xml','<document/>' if kind=='docx' else '<workbook/>')
    return f.getvalue()

@pytest.mark.parametrize('kind',['png','pdf','docx','xlsx'])
def test_real_upload_download_delete(client,db,kind):
    register(client)
    a=create(client)
    url='/api/achievements/'+a['id']+'/attachments'
    data=content(kind)
    r=client.post(url,params={'filename':'交付物.'+kind},content=data,headers={'Content-Type':'application/octet-stream'})
    assert r.status_code==201,r.text
    eid=r.json()['id']
    artifact=db.scalar(select(Artifact).where(Artifact.workspace_id==UUID(a['workspace_id'])))
    assert (get_settings().upload_root/artifact.storage_path).read_bytes()==data
    result=client.get(url+'/'+eid)
    assert result.content==data and 'attachment' in result.headers['content-disposition']
    assert client.get(url+'/'+eid+'?preview=true').status_code==200
    assert client.delete(url+'/'+eid).status_code==204
    assert not (get_settings().upload_root/artifact.storage_path).exists()
    assert client.get(url+'/'+eid).status_code==404

def test_isolation_and_rejected_files(client):
    register(client)
    p=create_project(client);t=create_task(client)
    a=create(client)
    url='/api/achievements/'+a['id']
    r=client.post(url+'/attachments',params={'filename':'proof.png'},content=content('png'))
    eid=r.json()['id']
    for name,data,status in [('../bad.pdf',content('pdf'),400),('bad.exe',b'xx',415),('fake.png',b'hello',415),('big.pdf',b'x'*(10*1024*1024+1),413),('x.pdf',b'',413)]:
        assert client.post(url+'/attachments',params={'filename':name},content=data).status_code==status
    client.post('/api/auth/logout')
    register(client,'other-evidence@example.test')
    assert client.get('/api/achievements').json()['total']==0
    assert client.get(url).status_code==404
    assert client.patch(url,json={'title':'越权'}).status_code==404
    assert client.delete(url).status_code==404
    assert client.post('/api/achievements',json={'title':'越权','project_id':p['id']}).status_code==404
    assert client.post('/api/achievements',json={'title':'越权','task_ids':[t['id']]}).status_code==404
    assert client.get(url+'/attachments/'+eid).status_code==404
    assert client.delete(url+'/attachments/'+eid).status_code==404
    assert client.post(url+'/attachments',params={'filename':'proof.png'},content=content('png')).status_code==404
    client.post('/api/auth/logout')
    assert client.get(url+'/attachments/'+eid).status_code==401

def test_delete_achievement_removes_file(client):
    register(client);a=create(client)
    url='/api/achievements/'+a['id']
    assert client.post(url+'/attachments',params={'filename':'test.png'},content=content('png')).status_code==201
    assert client.delete(url).status_code==204
    assert list(get_settings().upload_root.rglob('*'))==[] or not any(p.is_file() for p in get_settings().upload_root.rglob('*'))
