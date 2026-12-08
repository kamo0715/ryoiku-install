import os,sys,tempfile,runpy,asyncio,re
from pathlib import Path
from cryptography.fernet import Fernet
from io import BytesIO
from pypdf import PdfReader
import httpx
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as d:
    os.environ.update(APP_SECRET='S'*64,DATA_ENCRYPTION_KEY=Fernet.generate_key().decode(),APP_DB_PATH=str(Path(d)/'db.sqlite3'),APP_LOG_DIR=str(Path(d)/'logs'),APP_COOKIE_SECURE='false')
    import storage,app
    app.startup()
    storage.create_user('fixture-admin','fictional-test-password-1234','admin')
    fixtures=runpy.run_path(str(root/'tools/seed-demo-students.py'))
    fixtures['seed'](True)
    seed=runpy.run_path(str(root/'tools/seed-demo-activities.py'))['seed']
    assert seed(fixtures['FIXTURES'],False)==(10,0)
    assert seed(fixtures['FIXTURES'],True)==(10,0)
    assert seed(fixtures['FIXTURES'],True)==(0,10)
    with storage.conn() as c:
        assert c.execute('SELECT count(*) FROM plans').fetchone()[0]==20
        assert c.execute('SELECT count(*) FROM support_plans').fetchone()[0]==10
    async def test():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app.app),base_url='http://testserver') as client:
            first=storage.all_children()[0]['id']
            response=await client.get(f'/children/{first}/demo-day-flow')
            assert response.status_code in (302,303,401,403)
            p=await client.get('/login')
            csrf=re.search(r'name="_csrf"\s+value="([^"]+)"',p.text).group(1)
            assert (await client.post('/login',data={'_csrf':csrf,'username':'fixture-admin','password':'fictional-test-password-1234'})).status_code==303
            for ch in storage.all_children():
                url=f'/children/{ch["id"]}/demo-day-flow'
                p=await client.get(url)
                assert p.status_code==200 and '15:30' in p.text and '完全架空' in p.text
                for audience in ('staff','child'):
                    r=await client.get(url+'/pdf/'+audience)
                    assert r.status_code==200 and r.content.startswith(b'%PDF-')
                    assert len(PdfReader(BytesIO(r.content)).pages)==1
                assert (await client.get(url+'/pdf/agency')).status_code==404
    asyncio.run(test())
    print('PASS 20 fictional curricula, 10 saved schedules, 20 one-page PDFs, login guard, duplicate protection')
