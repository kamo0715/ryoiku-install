"""Request-scoped editor recovery. All records fictional, external AI mocked."""
import asyncio,os,re,sys,tempfile,json,html
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'upload_to_domain_root/_private/app'),str(ROOT/'upload_to_domain_root/_private/vendor')]
from cryptography.fernet import Fernet
with tempfile.TemporaryDirectory() as td:
    os.environ.update(APP_SECRET='S'*64,DATA_ENCRYPTION_KEY=Fernet.generate_key().decode(),APP_DB_PATH=str(Path(td)/'db.sqlite3'),APP_LOG_DIR=str(Path(td)/'logs'),APP_COOKIE_SECURE='false')
    import app as webapp,storage,httpx
    webapp.startup()
    storage.create_user('test_staff','fictional-testing-password-1234','staff')
    actor=storage.auth('test_staff','fictional-testing-password-1234')
    cid=storage.new_child('ERR-001',{'name':'架空テスト利用者'},actor['id'])
    def csrf(s):return re.search(r'name="_csrf"\s+value="([^"]+)"',s).group(1)
    def errors(s):return json.loads(html.unescape(re.search(r'data-field-errors="([^"]*)"',s).group(1)))
    async def main():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=webapp.app),base_url='http://testserver',follow_redirects=False) as c:
            p=await c.get('/login')
            assert (await c.post('/login',data={'_csrf':csrf(p.text),'username':'test_staff','password':'fictional-testing-password-1234'})).status_code==303
            url=f'/children/{cid}/generate'
            p=await c.get(url)
            single={'_csrf':csrf(p.text),'consent':'yes','activity_mode':'minecraft','theme':'架空の活動テーマ','duration':'10','preferences':'架空の配慮事項','after_generate':'detail'}
            r=await c.post(url,data=single)
            assert r.status_code==200 and 'data-recovery-mode="single"' in r.text
            assert errors(r.text).keys()=={'duration'} and '架空の活動テーマ' in r.text and '架空の配慮事項' in r.text
            assert 'value="10" required' in r.text
            assert len(storage.plans_for_child(cid))==0
            single['duration']='30'
            orig=webapp.generate
            async def fail(*args,**kwargs):raise webapp.GenerationError('TEST_FAILURE','架空の通信エラー')
            webapp.generate=fail
            r=await c.post(url,data=single)
            assert r.status_code==200 and errors(r.text)=={} and '架空の活動テーマ' in r.text
            batch={'_csrf':csrf(p.text),'batch_consented':'yes'}
            for i in (1,3,5):
                batch.update({f'batch_enabled_{i}':'yes',f'batch_mode_{i}':'minecraft',f'batch_duration_{i}':'30',f'batch_theme_{i}':f'架空活動{i}'})
            batch['batch_duration_3']='5'
            r=await c.post(url+'-batch',data=batch)
            assert r.status_code==200 and errors(r.text).keys()=={'batch_duration_3'}
            assert 'data-recovery-mode="batch"' in r.text and all(f'架空活動{i}' in r.text for i in (1,3,5))
            assert re.search(r'name="batch_enabled_5"[^>]*checked',r.text)
            batch['batch_duration_3']='30'
            r=await c.post(url+'-batch',data=batch)
            assert r.status_code==200 and errors(r.text)=={} and '架空活動5' in r.text
            assert len(storage.plans_for_child(cid))==0
            webapp.generate=orig
            storage.set_setting('provider','openai')
            storage.set_setting('model','gpt-4o-mini')
            p=await c.post(url,data=single)
            assert 'name="privacy_nonce"' in p.text
            r=await c.post(url,data={**single,'return_to_editor':'yes'})
            assert r.status_code==200 and '架空の活動テーマ' in r.text and 'data-recovery-mode="single"' in r.text
            p=await c.post(url+'-batch',data=batch)
            assert 'name="batch_privacy_nonce"' in p.text
            r=await c.post(url+'-batch',data={**batch,'return_to_editor':'yes'})
            assert r.status_code==200 and '架空活動5' in r.text
            assert len(storage.plans_for_child(cid))==0
            storage.set_setting('provider','demo')
            assert (await c.post(url,data=single)).status_code==303
            assert (await c.post(url+'-batch',data=batch)).status_code==303
            assert len(storage.plans_for_child(cid))==4
            print('PASS input recovery, field errors, privacy back, atomic successful retry')
    asyncio.run(main())
