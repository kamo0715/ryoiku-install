"""Regression: failed export returns the original input, then succeeds after correction."""
import os,tempfile,asyncio,re,json,html
from pathlib import Path
from cryptography.fernet import Fernet
import httpx
with tempfile.TemporaryDirectory() as d:
    os.environ.update(APP_SECRET='S'*64,DATA_ENCRYPTION_KEY=Fernet.generate_key().decode(),APP_DB_PATH=str(Path(d)/'db.sqlite3'),APP_LOG_DIR=str(Path(d)/'logs'),APP_COOKIE_SECURE='false')
    import app,storage,ai
    app.startup()
    storage.create_user('recover-admin','fictional-testing-password-1234','admin')
    uid=storage.list_users()[0]['id']
    cid=storage.new_child('RECOVERY-001',{'name':'架空の生徒','grade':'中学2年','age_band':'中学生'},uid)
    sid,_=storage.new_support(cid,{'short_goal':'選択する'},uid)
    pid=storage.add_plan(cid,sid,ai.demo_plan({'short_goal':'選択する'},{'activity_mode':'other','kind_code':'typing','duration':30}),'demo','demo',uid)
    async def test():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app.app),base_url='http://testserver') as c:
            def csrf(r):return re.search(r'name="_csrf"\s+value="([^"]+)"',r.text).group(1)
            p=await c.get('/login')
            assert (await c.post('/login',data={'_csrf':csrf(p),'username':'recover-admin','password':'fictional-testing-password-1234'})).status_code==303
            p=await c.get(f'/plans/{pid}/day-flow')
            f={'_csrf':csrf(p),'audience':'child','start_time':'15:10','event_date':'2026-12-08','location':'架空活動室','child_heading':'架空予定','child_message':'架空メモ','child_review':'yes',f'include_{pid}':'yes',f'order_{pid}':'1','before_0_phase':'準備','before_0_minutes':'10','before_0_child_action':'準備する',f'plan_{pid}_source_0_child_action':'入力した活動',f'child_plan_{pid}_label':'長'*27}
            for fmt in ('pdf','docx','xlsx'):
                r=await c.post(f'/plans/{pid}/day-flow/export/{fmt}',data=f)
                assert r.status_code==200 and 'id="day-flow-form"' in r.text
                vals=json.loads(html.unescape(re.search(r'data-recovery-values="([^"]*)"',r.text).group(1)))
                for key,value in f.items():
                    if key!='_csrf':assert vals[key]==value,(key,vals)
            f[f'child_plan_{pid}_label']='練習'
            r=await c.post(f'/plans/{pid}/day-flow/export/pdf',data=f)
            assert r.status_code==200 and r.content.startswith(b'%PDF-')
            p=await c.get(f'/plans/{pid}/edit')
            r=await c.post(f'/plans/{pid}/edit',data={'_csrf':csrf(p),'title':'入力した題名','step_0_minutes':'-2','step_0_child_action':'架空の編集','review_note':'入力した確認メモ'})
            assert r.status_code==200 and '入力した題名' in r.text and '架空の編集' in r.text and '入力した確認メモ' in r.text and 'aria-invalid="true"' in r.text
            assert storage.get_plan(pid)['data']['title']!='入力した題名'
            p=await c.get(f'/children/{cid}/edit')
            r=await c.post(f'/children/{cid}/edit',data={'_csrf':csrf(p),'name':'','interests':'消してはいけない入力'})
            assert r.status_code==200 and '消してはいけない入力' in r.text
            p=await c.get(f'/children/{cid}/support/new')
            r=await c.post(f'/children/{cid}/support/new',data={'_csrf':csrf(p),'ocr_preview_token':'invalid','short_goal':'保持される目標'})
            assert r.status_code==200 and '保持される目標' in r.text and 'ocr_preview_token' in r.text
            assert len(storage.support_history(cid))==1
            assert (await c.post(f'/plans/{pid}/day-flow/export/pdf',data={'_csrf':'wrong'})).status_code==403
    asyncio.run(test())
    print('PASS recover day-flow PDF/DOCX/XLSX, retry, plan edit, child edit, support source check, CSRF')
