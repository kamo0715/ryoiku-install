"""Real Chromium UI checks using fictional data only. No external AI."""
import os,sys,tempfile,subprocess,time,shutil,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
repo=Path(__file__).resolve().parents[1]
app=repo/'docker-lan-v2.31/upload_to_domain_root/_private/app'
vendor=app.parent/'vendor'
sys.path.insert(0,str(vendor))
from cryptography.fernet import Fernet
with tempfile.TemporaryDirectory(prefix='ryoiku-browser-') as td:
    env=os.environ.copy()
    env.update(APP_SECRET='S'*64,DATA_ENCRYPTION_KEY=Fernet.generate_key().decode(),APP_DB_PATH=str(Path(td)/'db.sqlite3'),APP_LOG_DIR=str(Path(td)/'logs'),APP_COOKIE_SECURE='false',PYTHONPATH=os.pathsep.join([str(app),str(vendor)]))
    seed="""import app,storage
app.startup()
storage.create_user('browser_staff','fictional-ui-password-1234','staff')
a=storage.auth('browser_staff','fictional-ui-password-1234')
cid=storage.new_child('UI-001',{'name':'テスト利用者あおい','grade':'中学2年','age_band':'中学生'},a['id'])
storage.new_child('UI-002',{'name':'テスト利用者ひかり','grade':'高校1年','age_band':'高校生'},a['id'])
storage.new_support(cid,{'short_goal':'選択肢から希望を伝える','long_goal':'自分から相談する','assessment':'予告が役立つ'},a['id'])
"""
    subprocess.run([sys.executable,'-c',seed],env=env,cwd=app,check=True)
    server=subprocess.Popen([sys.executable,'-m','uvicorn','app:app','--host','127.0.0.1','--port','18731'],env=env,cwd=app,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    url='http://127.0.0.1:18731'
    try:
        for _ in range(100):
            try:
                with urllib.request.urlopen(url+'/login',timeout=1):break
            except Exception:time.sleep(.2)
        else:raise RuntimeError('test server did not start')
        out=Path(os.environ.get('UI_SCREENSHOTS',str(repo/'workspace-screens')));out.mkdir(parents=True,exist_ok=True)
        with sync_playwright() as p:
            engine=os.environ.get('RYOIKU_BROWSER','chromium')
            browser=getattr(p,engine).launch(headless=True)
            for width,height in ((320,700),(360,800),(390,844),(768,1024),(820,1180),(1024,768),(844,390),(1280,900)):
                page=browser.new_page(viewport={'width':width,'height':height},color_scheme=os.environ.get('UI_THEME','light'),has_touch=width<1100)
                errors=[]
                page.on('pageerror',lambda e:errors.append(str(e)))
                def fits():
                    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth+1'), (width,page.url,page.evaluate('document.documentElement.scrollWidth'))
                page.goto(url+'/login')
                page.locator('input[name=username]').fill('browser_staff')
                page.locator('input[name=password]').fill('fictional-ui-password-1234')
                page.locator('input[name=password]').press('Enter')
                expect(page.locator('#filter')).to_be_visible()
                theme=os.environ.get('UI_THEME','light')
                assert page.evaluate("getComputedStyle(document.documentElement).colorScheme")==theme
                assert page.evaluate("getComputedStyle(document.body).backgroundColor")==('rgb(17, 27, 38)' if theme=='dark' else 'rgb(244, 246, 249)')
                page.locator('#filter').fill('あおい')
                expect(page.locator('.roster-row:visible')).to_have_count(1)
                fits()
                if width<=700 and height>480: expect(page.locator('[data-mobile-dock]')).to_be_visible()
                else: expect(page.locator('[data-mobile-dock]')).to_be_hidden()
                page.locator('.roster-row:visible').click()
                expect(page.locator('#today')).to_be_visible()
                expect(page.locator('.clarity-tasks .task-card')).to_have_count(4)
                page.locator('.clarity-tasks a[href$="mode=single"]').click()
                expect(page.locator('[data-workflow-panel="single"]')).to_be_visible()
                page.locator('#genform .duration-choices').get_by_role('button',name='30分',exact=True).click()
                expect(page.locator('#genform input[name=duration]')).to_have_value('30')
                page.go_back()
                expect(page.locator('#today')).to_be_visible()
                expect(page.locator('#support')).to_be_hidden()
                fits();page.screenshot(path=str(out/f'today-{width}.png'),full_page=True)
                child_url=page.url
                for section in ('support','curricula','profile','today'):
                    page.locator(f'[data-section-link="{section}"]').click()
                    expect(page.locator('#'+section)).to_be_visible()
                    expect(page.locator('[data-workspace-section]:visible')).to_have_count(1)
                    fits()
                page.locator('a.task-card[href$="mode=saved"]').click()
                expect(page.locator('[data-workflow-panel="saved"]')).to_be_visible()
                expect(page.locator('[data-workflow-panel="batch"]')).to_be_hidden()
                fits()
                page.locator('[data-workflow-choice="batch"]').click()
                expect(page.locator('[data-workflow-panel="batch"]')).to_be_visible()
                expect(page.locator('[data-workflow-panel="saved"]')).to_be_hidden()
                fits();page.screenshot(path=str(out/f'generate-{width}.png'),full_page=True)
                page.locator('[data-workflow-choice="single"]').click()
                expect(page.locator('#genform')).to_be_visible()
                expect(page.locator('#genform .workflow-submit')).to_have_attribute('data-mobile-sticky','')
                if width<=700 and height>480:
                    expect(page.locator('[data-mobile-action]')).to_be_visible()
                    page.locator('[data-mobile-action]').click()
                    expect(page.locator('#generateButton')).to_be_focused()
                page.locator('#genform input[name=duration]').fill('10')
                page.locator('#genform input[name=duration]').evaluate('(el)=>el.reportValidity()')
                expect(page.locator('#genform input[name=duration]')).to_have_attribute('aria-invalid','true')
                page.locator('#genform input[name=duration]').fill('30')
                fits()
                page.goto(child_url.split('#')[0]+'#support')
                expect(page.locator('#support')).to_be_visible()
                page.locator('#support a[href$="/support/new"]').click()
                expect(page.get_by_text('下書き保存（この計画のみ）',exact=True)).to_be_visible()
                fits()
                assert not errors,(width,errors)
                page.emulate_media(color_scheme='dark' if theme=='light' else 'light')
                assert page.evaluate("getComputedStyle(document.documentElement).colorScheme")==('dark' if theme=='light' else 'light')
                print('PASS responsive actual browser workspace',engine,width)
                page.close()
            browser.close()
    finally:
        server.terminate()
        try:server.wait(timeout=5)
        except subprocess.TimeoutExpired:server.kill()
