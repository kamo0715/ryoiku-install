"""Exercise the reorganized workspace against the actual app using fictional records."""
import asyncio,os,re,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'upload_to_domain_root/_private/app'),str(ROOT/'upload_to_domain_root/_private/vendor')]
from cryptography.fernet import Fernet
with tempfile.TemporaryDirectory(prefix='ryoiku-workspace-') as td:
    os.environ.update(APP_SECRET='S'*64,DATA_ENCRYPTION_KEY=Fernet.generate_key().decode(),APP_DB_PATH=str(Path(td)/'db.sqlite3'),APP_LOG_DIR=str(Path(td)/'logs'),APP_COOKIE_SECURE='false')
    import app as webapp,storage,httpx
    webapp.startup()
    for role in ('admin','staff'):
        storage.create_user('test_'+role,'fictional-testing-password-1234',role)
    staff=storage.auth('test_staff','fictional-testing-password-1234')
    cid=storage.new_child('WORKSPACE-001',{'name':'架空の利用者','grade':'中学2年','age_band':'junior'},staff['id'])
    def csrf(s):
        return re.search(r'name="_csrf"\s+value="([^"]+)"',s).group(1)
    async def main():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=webapp.app),base_url='http://testserver',follow_redirects=False) as client:
            p=await client.get('/login')
            assert (await client.post('/login',data={'_csrf':csrf(p.text),'username':'test_staff','password':'fictional-testing-password-1234'})).status_code==303
            home=await client.get('/')
            assert home.status_code==200 and '利用者を選ぶ' in home.text and '架空の利用者' in home.text
            assert '/admin/users' not in home.text and '/account/password' in home.text
            detail=await client.get(f'/children/{cid}')
            assert detail.status_code==200 and 'data-section-nav' in detail.text
            for section in ('today','support','curricula','profile'):
                assert f'data-section-link="{section}"' in detail.text
                assert f'id="{section}" class="workspace-section"' in detail.text
            assert f'/children/{cid}/generate?mode=saved' in detail.text
            assert f'/children/{cid}/handoff' in detail.text
            for path in ('/static/workspace.css','/static/workspace.js'):
                assert (await client.get(path)).status_code==200
            gen=await client.get(f'/children/{cid}/generate?mode=single')
            assert gen.status_code==200 and 'name="after_generate"' in gen.text
            post=await client.post(f'/children/{cid}/generate',data={'_csrf':csrf(gen.text),'consent':'yes','activity_mode':'minecraft','duration':'30','theme':'架空の活動','after_generate':'detail'})
            assert post.status_code==303,post.text[:500]
            path=post.headers['location']
            plan=await client.get(path)
            assert plan.status_code==200 and 'activity-record' in plan.text and 'plan-export-menu' in plan.text
            day=await client.get(path+'/day-flow')
            assert day.status_code==200 and 'schedule-date' in day.text and 'output-options' in day.text
            detail=await client.get(f'/children/{cid}')
            assert 'data-record-item' in detail.text and storage.plans_for_child(cid)[0]['activity_title']
            assert (await client.get('/admin/users')).status_code in (401,403)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=webapp.app),base_url='http://testserver',follow_redirects=False) as client:
            p=await client.get('/login')
            assert (await client.post('/login',data={'_csrf':csrf(p.text),'username':'test_admin','password':'fictional-testing-password-1234'})).status_code==303
            page=await client.get('/')
            assert '管理者メニュー' in page.text
            for path in ('/admin/settings','/admin/users','/admin/logs','/children/deleted'):
                assert path in page.text
                assert (await client.get(path)).status_code==200
        print('PASS workspace links, roles, existing generation, activity name and daily flow')
    asyncio.run(main())
