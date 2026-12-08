"""療育カリキュラム計画書案の職員用Webアプリ。外部公開には追加認証が必要。"""
import asyncio
import time
import re
import secrets
import hashlib
import json
import sqlite3
import uuid
from datetime import date, datetime, timezone, timedelta
from io import BytesIO, StringIO
from zipfile import ZipFile, ZIP_DEFLATED
import csv
from collections import deque
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, StreamingResponse
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from settings import ROOT, APP_SECRET, COOKIE_SECURE, check_settings, LOG_DIR
from storage import (init_db,init_records,conn,now,create_user,auth,user_by_id,list_users,
  new_child,get_child,all_children,deleted_children,child_history_counts,edit_child,archive_child,restore_child,new_support,get_support,
  add_handoff,latest_handoff,handoff_history,handoff_count,
  save_support_draft,get_support_draft,delete_support_draft,
  support_history,latest_support,add_plan,add_plans_batch,get_plan,plans_for_child,save_plan,approve_plan,
  add_record,plan_records,get_setting,set_setting,activity,error,
  change_user_role,change_user_status,reset_user_password,user_exists,
  consume_password_reset_code, set_ai_credential, delete_ai_credential, ai_credential_status)
from ai import generate,GenerationError,validate,DOMAINS,BASIC,attach_completion_metadata,ACTIVITY_MODES,OTHER_KINDS,curriculum_context
from providers import PROVIDERS
from privacy import build_minimal_payload, check_minimal_payload
from catalog import CATEGORY_GROUPS, CATEGORY_FOCUS, CATEGORY_SAFETY
from exporters import make_pdf,make_docx,make_xlsx,OFFICIAL,VERIFY
from text_import import TextImportError, parse_support_text
from day_flow import FlowError, make_flow_pdf, make_flow_docx, make_flow_xlsx, MAX_TOTAL, MAX_STEPS
from day_flow_multi import parse_multi_input, MAX_PLANS
from child_day_flow import make_child_flow_pdf, make_child_flow_docx, make_child_flow_xlsx
from pdf_text_only import extract_support_pdf, MAX_PDF_BYTES

app=FastAPI(title='療育カリキュラム計画システム',docs_url=None,redoc_url=None,openapi_url=None)
app.add_middleware(SessionMiddleware,secret_key=APP_SECRET,https_only=COOKIE_SECURE,
                  same_site='lax',max_age=60*60*8,session_cookie='ryoiku_session')
app.mount('/static', StaticFiles(directory=str(ROOT/'static')), name='static')
templates=Jinja2Templates(directory=str(ROOT/'templates'))

def safe_route(request):
    route=request.scope.get('route')
    return getattr(route,'path','unmatched_request')

@app.on_event('startup')
def startup():
    check_settings()
    init_db();init_records()
    activity('startup','','service_start',status='success')

# Strict CSP is possible because scripts and styles are served as local files.
CSP = "; ".join([
    "default-src 'self'", "script-src 'self'", "style-src 'self'",
    "img-src 'self' data:", "font-src 'self'", "connect-src 'self'",
    "object-src 'none'", "base-uri 'none'", "frame-ancestors 'none'",
    "form-action 'self'", "manifest-src 'self'",
    "require-trusted-types-for 'script'",
])

def security_headers(request: Request, response):
    response.headers['Content-Security-Policy'] = CSP
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'no-referrer'
    response.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=(), payment=()'
    response.headers['Cross-Origin-Resource-Policy'] = 'same-origin'
    if COOKIE_SECURE and request.url.scheme == 'https':
        response.headers['Strict-Transport-Security'] = 'max-age=31536000'
    if request.url.path.startswith('/static/'):
        response.headers['Cache-Control'] = 'public, max-age=3600'
    else:
        response.headers['Cache-Control'] = 'no-store, private'
    return response

@app.middleware('http')
async def audit(request:Request,call_next):
    request.state.request_id=uuid.uuid4().hex[:12]
    try:
        # Extra browser-origin defense; CSRF tokens remain mandatory for all POSTs.
        if request.method not in ('GET','HEAD','OPTIONS') and request.headers.get('sec-fetch-site') == 'cross-site':
            error(request.state.request_id, '', safe_route(request), 'FETCH_METADATA',
                  '別のサイトからの操作は許可されていません。画面に戻ってやり直してください。')
            activity(request.state.request_id, '', 'blocked_cross_site_request', status='failed')
            return security_headers(request, PlainTextResponse(
                '別のサイトからの操作は許可されていません。画面に戻ってやり直してください。',status_code=403))
        response=await call_next(request)
        try: uid=request.scope.get('session',{}).get('uid','')
        except Exception:uid=''
        if not request.url.path.startswith('/static'):
            activity(request.state.request_id,uid,f'{request.method} {safe_route(request)}',
                     status='ok' if response.status_code<400 else 'failed',detail=str(response.status_code))
        return security_headers(request,response)
    except Exception as exc:
        try: uid=request.scope.get('session',{}).get('uid','')
        except Exception:uid=''
        error(request.state.request_id,uid,safe_route(request),'SERVER',
              '処理中に問題が発生しました。管理者に表示された受付番号をお伝えください。',exc)
        activity(request.state.request_id,uid,safe_route(request),status='error',detail='500')
        return security_headers(request,templates.TemplateResponse(request,'message.html',{'message':
           'サーバーで処理を完了できませんでした。管理者へ受付番号をお伝えください。',
           'request_id':request.state.request_id},status_code=500))

@app.exception_handler(HTTPException)
async def http_error(request:Request,exc:HTTPException):
    if exc.status_code==401: return RedirectResponse('/login',status_code=303)
    msg={403:'この操作を行う権限がありません。',404:'指定されたデータが見つかりません。',
         400:'入力内容を確認してください。',413:'入力データが大きすぎます。'}.get(exc.status_code,'操作を完了できませんでした。')
    error(request.state.request_id,request.session.get('uid',''),safe_route(request),
          f'HTTP_{exc.status_code}',msg,exc)
    return templates.TemplateResponse(request,'message.html',{'message':msg,'request_id':request.state.request_id},status_code=exc.status_code)

@app.exception_handler(RequestValidationError)
async def validation_error(request:Request,exc:RequestValidationError):
    msg='入力が不足しているか、書式に誤りがあります。必須項目を確認してください。'
    error(request.state.request_id,request.session.get('uid',''),safe_route(request),'FORM',msg,exc)
    return templates.TemplateResponse(request,'message.html',{'message':msg,'request_id':request.state.request_id},status_code=422)


def csrf(request:Request):
    if not request.session.get('csrf'):
        request.session['csrf']=secrets.token_urlsafe(32)
    return request.session['csrf']

async def checked_form(request:Request):
    form=await request.form()
    if not secrets.compare_digest(str(form.get('_csrf','')),str(csrf(request))):
        raise HTTPException(403)
    return form

def actor(request:Request,roles=None):
    uid=request.session.get('uid')
    user=user_by_id(uid) if uid else None
    if not user or request.session.get('sv')!=user['session_version']:raise HTTPException(401)
    if roles and user['role'] not in roles:raise HTTPException(403)
    return user

def view(request:Request,page:str,**ctx):
    user=user_by_id(request.session.get('uid')) if request.session.get('uid') else None
    if user and request.session.get('sv')!=user['session_version']: user=None
    data=dict(request=request, user=user, csrf=csrf(request), domains=DOMAINS,
              source_url=OFFICIAL, source_date=VERIFY,provider=get_setting('provider','demo'),
              model=get_setting('model','demo'),activity_modes=ACTIVITY_MODES,other_kinds=OTHER_KINDS,category_groups=CATEGORY_GROUPS,category_focus=CATEGORY_FOCUS,category_safety=CATEGORY_SAFETY,**ctx)
    return templates.TemplateResponse(request,page,data)

def go(path):return RedirectResponse(path,status_code=303)

def form_values(form,names,limit=8000):
    d={}
    for key in names:
        val=str(form.get(key,'')).strip()
        if len(val)>limit: raise HTTPException(413)
        d[key]=val
    return d

CHILD_FIELDS=['name','age_band','grade','interests','strengths','needs','sensory_notes','participation_notes']
SUPPORT_FIELDS=['period_start','period_end','child_intentions','family_intentions','assessment',
 'long_goal','short_goal','support_policy','domain_health','domain_motor','domain_cognition',
 'domain_language','domain_social','accommodation','family_support','transition_support',
 'community_support','other_notes','original_text']

@app.get('/login',response_class=HTMLResponse)
async def login_page(request:Request):
    if request.session.get('uid'):
        u=user_by_id(request.session['uid'])
        if u and request.session.get('sv')==u['session_version']:return go('/')
    return view(request,'login.html',success=('パスワードが変更されました。新しいパスワードでログインしてください。' if request.query_params.get('password_changed')=='1' else ''))

LOGIN_ATTEMPTS={}
@app.post('/login')
async def login(request:Request):
    form=await checked_form(request)
    username=str(form.get('username','')).strip()[:80]
    password=str(form.get('password',''))
    # 簡易レート制限。複数ワーカー/複数サーバーではリバースプロキシ側で制限が必要。
    ip=request.client.host if request.client else ''
    current=datetime.utcnow().timestamp()
    prior=[t for t in LOGIN_ATTEMPTS.get(ip,[]) if current-t<600]
    if len(prior)>=10:
        return view(request,'login.html',message='ログイン試行が多すぎます。10分後に再度お試しください。')
    user=auth(username,password)
    if not user:
        prior.append(current);LOGIN_ATTEMPTS[ip]=prior
        error(request.state.request_id,'','login','LOGIN_FAIL','ユーザー名またはパスワードが一致しません。')
        return view(request,'login.html',message='ユーザー名またはパスワードを確認してください。')
    LOGIN_ATTEMPTS.pop(ip,None)
    request.session.clear();request.session['uid']=user['id'];request.session['sv']=user['session_version'];csrf(request)
    activity(request.state.request_id,user['id'],'login',status='success')
    return go('/')

@app.post('/logout')
async def logout(request:Request):
    user=actor(request);await checked_form(request)
    activity(request.state.request_id,user['id'],'logout',status='success')
    request.session.clear();return go('/login')

# Log-in required for self-service change; an unauthenticated reset needs a
# server-generated one-time code (never a public "reset admin" button).
@app.get('/account/password')
async def account_password_page(request:Request):
    actor(request)
    return view(request,'account_password.html')

@app.post('/account/password')
async def account_password_post(request:Request):
    user=actor(request)
    f=await checked_form(request)
    old=str(f.get('current_password',''))
    new=str(f.get('new_password',''))
    confirm=str(f.get('confirm_password',''))
    if new!=confirm:
        return view(request,'account_password.html',message='新しいパスワードと確認用の入力が一致しません。')
    if not (12<=len(new)<=256):
        return view(request,'account_password.html',message='新しいパスワードは12～256文字にしてください。')
    if not auth(user['username'],old):
        activity(request.state.request_id,user['id'],'change_own_password',status='failed')
        return view(request,'account_password.html',message='現在のパスワードが一致しません。')
    if old==new:
        return view(request,'account_password.html',message='現在とは異なるパスワードを指定してください。')
    reset_user_password(user['id'],new)
    activity(request.state.request_id,user['id'],'change_own_password',status='success')
    request.session.clear()
    return go('/login?password_changed=1')

@app.get('/password/recover')
async def password_recover_page(request:Request):
    return view(request,'password_recover.html')

RECOVERY_ATTEMPTS={}
@app.post('/password/recover')
async def password_recover_post(request:Request):
    f=await checked_form(request)
    ip=request.client.host if request.client else ''
    current=datetime.utcnow().timestamp()
    recent=[t for t in RECOVERY_ATTEMPTS.get(ip,[]) if current-t<600]
    if len(recent)>=10:
        activity(request.state.request_id,'','password_recovery',status='rate_limited')
        return view(request,'password_recover.html',message='試行回数が多すぎます。10分後に再度お試しください。')
    recent.append(current);RECOVERY_ATTEMPTS[ip]=recent
    # Keep the in-memory limiter bounded in normal single-worker operation.
    if len(RECOVERY_ATTEMPTS)>3000:
        for key in list(RECOVERY_ATTEMPTS)[:1500]:
            if not any(current-t<600 for t in RECOVERY_ATTEMPTS[key]):
                RECOVERY_ATTEMPTS.pop(key,None)
    username=str(f.get('username','')).strip()
    code=str(f.get('reset_code','')).strip()
    pw=str(f.get('new_password',''))
    confirm=str(f.get('confirm_password',''))
    if pw!=confirm or not (12<=len(pw)<=256):
        return view(request,'password_recover.html',message='新しいパスワードは12～256文字で、確認用と一致させてください。')
    success=consume_password_reset_code(username,code,pw)
    activity(request.state.request_id,'','password_recovery',status='success' if success else 'failed')
    if not success:
        return view(request,'password_recover.html',message='ユーザー名と復旧コードを確認してください。期限切れや使用済みの場合は、新しいコードが必要です。')
    request.session.clear()
    return go('/login?password_changed=1')

@app.get('/')
async def home(request:Request):
    actor(request)
    children=all_children()
    return view(request,'home.html',children=children,total=len(children))

@app.get('/children/deleted')
async def children_deleted(request:Request):
    actor(request,('admin',))
    return view(request,'deleted_children.html',children=deleted_children())

@app.get('/children/new')
async def child_new(request:Request):
    actor(request)
    return view(request,'child_form.html',child=None,title='利用者の新規登録')

@app.post('/children/new')
async def child_add(request:Request):
    user=actor(request);f=await checked_form(request)
    data=form_values(f,CHILD_FIELDS)
    code=str(f.get('code','')).strip()
    if not data['name'] or len(data['name'])>100 or not re.fullmatch(r'[A-Za-z0-9_\-]{2,30}',code):
        return view(request,'child_form.html',child={'code':code,'data':data},title='利用者の新規登録',message='名前と利用者管理番号（英数字2～30文字）を確認してください。')
    try:cid=new_child(code,data,user['id'])
    except sqlite3.IntegrityError:
        return view(request,'child_form.html',child={'code':code,'data':data},title='利用者の新規登録',message='その利用者管理番号は既に登録されています。')
    activity(request.state.request_id,user['id'],'create_child',cid)
    return go(f'/children/{cid}')

HANDOFF_STATES={
    'not_started':'まだ始めていない',
    'in_progress':'取り組み中',
    'paused':'一時中断',
    'completed':'いったん完了',
}
HANDOFF_FIELDS=['current_work','progress','next_step','support_notes']

def handoff_display(entry):
    if entry is None:return None
    timestamp=datetime.fromisoformat(entry['created_at'])
    entry['updated_jst']=timestamp.astimezone(timezone(timedelta(hours=9))).strftime('%Y/%m/%d %H:%M')
    entry['state_label']=HANDOFF_STATES.get(entry['data'].get('state'), '状態未設定')
    return entry

@app.get('/children/{cid}/handoff')
async def child_handoff_page(request:Request,cid:int):
    actor(request)
    child=get_child(cid)
    if not child:raise HTTPException(404)
    page_raw=request.query_params.get('page','1')
    if not page_raw.isdecimal() or not 1<=int(page_raw)<=5000:
        raise HTTPException(400)
    page=int(page_raw)
    total=handoff_count(cid)
    if page>1 and (page-1)*20>=total:raise HTTPException(404)
    history=[handoff_display(x) for x in handoff_history(cid,limit=20,offset=(page-1)*20)]
    latest=handoff_display(latest_handoff(cid))
    values={k:latest['data'].get(k,'') if latest else '' for k in HANDOFF_FIELDS}
    values['state']=latest['data'].get('state','in_progress') if latest else 'in_progress'
    return view(request,'handoff.html',child=child,latest=latest,history=history,
                total=total,history_page=page,fields=values,states=HANDOFF_STATES,
                saved=request.query_params.get('saved')=='1')

@app.post('/children/{cid}/handoff')
async def child_handoff_save(request:Request,cid:int):
    user=actor(request)
    child=get_child(cid)
    if not child:raise HTTPException(404)
    form=await checked_form(request)
    values=form_values(form,HANDOFF_FIELDS,limit=1500)
    values['state']=str(form.get('state','')).strip()
    expected=str(form.get('last_id','')).strip()
    if not expected.isdecimal() or len(expected)>12 or values['state'] not in HANDOFF_STATES:
        raise HTTPException(400)
    # No partial drafts. A successful submission adds exactly one history entry.
    if not any(values[key] for key in HANDOFF_FIELDS):
        message='引き継ぎ内容を少なくとも1項目入力してください。'
    else:
        try:
            new_id=add_handoff(cid,values,user['id'],int(expected))
        except ValueError as exc:
            message=('別の職員が先に更新しました。最新の内容を確認してから、再度保存してください。'
                     if 'updated by another staff member' in str(exc) else
                     '保存できませんでした。入力内容をご確認ください。')
        else:
            activity(request.state.request_id,user['id'],'save_student_handoff',cid,
                     detail='entry_id='+str(new_id))
            return go(f'/children/{cid}/handoff?saved=1')
    latest=handoff_display(latest_handoff(cid))
    return view(request,'handoff.html',child=child,latest=latest,
                history=[handoff_display(x) for x in handoff_history(cid,limit=20)],
                total=handoff_count(cid),history_page=1,fields=values,states=HANDOFF_STATES,
                message=message,saved=False)

@app.get('/children/{cid}')
async def child_page(request:Request,cid:int):
    actor(request)
    child=get_child(cid)
    if not child:raise HTTPException(404)
    supports=support_history(cid)
    return view(request,'child.html',child=child,supports=supports,plans=plans_for_child(cid),
                handoff=handoff_display(latest_handoff(cid)))

@app.get('/children/{cid}/edit')
async def child_edit_page(request:Request,cid:int):
    actor(request);child=get_child(cid)
    if not child:raise HTTPException(404)
    return view(request,'child_form.html',child=child,title='利用者情報を編集')

@app.post('/children/{cid}/edit')
async def child_update(request:Request,cid:int):
    user=actor(request);child=get_child(cid)
    if not child:raise HTTPException(404)
    f=await checked_form(request);data=form_values(f,CHILD_FIELDS)
    if not data['name'] or len(data['name'])>100:
        return view(request,'child_form.html',child={**child,'data':data},title='利用者情報を編集',message='利用者名を100文字以内で入力してください。')
    try:edit_child(cid,data)
    except sqlite3.Error as exc:
        error(request.state.request_id,user['id'],'edit_child','SAVE_ERROR','利用者情報を保存できませんでした。',exc)
        return view(request,'child_form.html',child={**child,'data':data},title='利用者情報を編集',message='保存できませんでした。入力内容を保持しています。受付番号：'+request.state.request_id)
    activity(request.state.request_id,user['id'],'edit_child',cid)
    return go(f'/children/{cid}')

@app.get('/children/{cid}/delete')
async def child_delete_page(request:Request,cid:int):
    actor(request,('admin',))
    child=get_child(cid)
    if not child:raise HTTPException(404)
    return view(request,'child_delete.html',child=child,counts=child_history_counts(cid))

@app.post('/children/{cid}/delete')
@app.post('/children/{cid}/archive')  # older bookmark compatibility; same checks required
async def child_delete(request:Request,cid:int):
    user=actor(request,('admin',))
    form=await checked_form(request)
    child=get_child(cid)
    if not child:raise HTTPException(404)
    confirmed_code=str(form.get('confirm_code','')).strip()
    if not secrets.compare_digest(confirmed_code,child['code']):
        activity(request.state.request_id,user['id'],'delete_child_rejected',cid,status='failed')
        return view(request,'child_delete.html',child=child,counts=child_history_counts(cid),
                    message='利用者管理番号が一致しません。削除は実行していません。')
    if archive_child(cid)!=1:raise HTTPException(404)
    activity(request.state.request_id,user['id'],'soft_delete_child',cid,status='success')
    return go('/children/deleted')

@app.post('/children/{cid}/restore')
async def child_restore(request:Request,cid:int):
    user=actor(request,('admin',))
    form=await checked_form(request)
    child=get_child(cid,include_archived=True)
    if not child or not child['archived']:raise HTTPException(404)
    confirmed_code=str(form.get('confirm_code','')).strip()
    if not secrets.compare_digest(confirmed_code,child['code']):
        activity(request.state.request_id,user['id'],'restore_child_rejected',cid,status='failed')
        return view(request,'deleted_children.html',children=deleted_children(),
                    message='利用者管理番号が一致しません。復元は実行していません。')
    if restore_child(cid)!=1:raise HTTPException(404)
    activity(request.state.request_id,user['id'],'restore_child',cid,status='success')
    return go(f'/children/{cid}')

@app.get('/children/{cid}/support/new')
async def support_page(request:Request,cid:int):
    user=actor(request);child=get_child(cid)
    if not child:raise HTTPException(404)
    prior=latest_support(cid)
    draft=get_support_draft(cid,user['id'])
    return view(request,'support_form.html',child=child,previous=prior,draft=draft,
               draft_needs_review=bool(draft and draft['requires_review']),
               form_data=draft['data'] if draft else (prior['data'] if prior else {}),
               support_fields=SUPPORT_FIELDS)

@app.post('/children/{cid}/support/draft')
async def support_save_draft(request:Request,cid:int):
    user=actor(request)
    child=get_child(cid)
    if not child:raise HTTPException(404)
    f=await checked_form(request)
    data=form_values(f,SUPPORT_FIELDS,20000)
    if not any(data.values()):
        return view(request,'support_form.html',child=child,previous=latest_support(cid),
                    form_data=data,message='下書きに保存する内容を入力してください。')
    earlier=get_support_draft(cid,user['id'])
    requires_review=bool(f.get('ocr_preview_token') or (earlier and earlier['requires_review']))
    save_support_draft(cid,data,user['id'],requires_review=requires_review)
    activity(request.state.request_id,user['id'],'support_draft_saved',cid)
    return go(f'/children/{cid}/support/new?draft_saved=1')

@app.post('/children/{cid}/support/draft/delete')
async def support_discard_draft(request:Request,cid:int):
    user=actor(request)
    if not get_child(cid):raise HTTPException(404)
    await checked_form(request)
    delete_support_draft(cid,user['id'])
    activity(request.state.request_id,user['id'],'support_draft_discarded',cid)
    return go(f'/children/{cid}/support/new')

@app.post('/children/{cid}/support/pdf')
async def support_pdf_text_import(request:Request,cid:int):
    """Selectable PDF text -> unconfirmed preview. No OCR, no file persisted."""
    user=actor(request)
    child=get_child(cid)
    if not child:raise HTTPException(404)
    form=await checked_form(request)
    previous=latest_support(cid)
    uploaded=form.get('pdf_file')
    if not hasattr(uploaded,'read') or not getattr(uploaded,'filename',''):
        return view(request,'support_form.html',child=child,previous=previous,form_data={},
                    ocr_message='文字情報があるPDFを選択してください。')
    blob=await uploaded.read(MAX_PDF_BYTES+1)
    await uploaded.close()
    try:
        text,scanned,warnings=await asyncio.to_thread(extract_support_pdf,blob)
        data,count,parse_warnings,names=parse_support_text(text)
        warnings.extend(parse_warnings)
        actual_name=re.sub(r'[\s　]+','',child['data'].get('name',''))
        possible=[x for x in names if x and re.sub(r'[\s　]+','',x)!=actual_name]
        if possible:
            warnings.insert(0,'PDFの氏名と選択した利用者が一致しない可能性があります。原本を確認してください。')
        token=secrets.token_urlsafe(20)
        request.session['ocr_preview']={'token':token,'cid':cid,'expires':int(time.time())+1800}
        activity(request.state.request_id,user['id'],'support_pdf_text_preview',cid,
                 detail=f'fields={count},name_warning={bool(possible)}')
        return view(request,'support_form.html',child=child,previous=previous,form_data=data,
                    ocr_preview=True,ocr_kind='文字PDF',ocr_token=token,ocr_count=count,ocr_warnings=warnings)
    except TextImportError as exc:
        activity(request.state.request_id,user['id'],'support_pdf_text_preview',cid,status='failed',detail=exc.code)
        return view(request,'support_form.html',child=child,previous=previous,form_data={},ocr_message=exc.message)

@app.post('/children/{cid}/support/analyze')
async def support_text_analyze(request:Request,cid:int):
    """Analyze pasted/OCR-copied plain text; suggestions only, never save here."""
    user=actor(request)
    child=get_child(cid)
    if not child:raise HTTPException(404)
    form=await checked_form(request)
    original=str(form.get('source_text',''))
    previous=latest_support(cid)
    if len(original)>18000:
        return view(request,'support_form.html',child=child,previous=previous,form_data={},
                    ocr_message='原文は18,000文字以下にしてください。')
    try:
        data,count,warnings,names=parse_support_text(original)
        actual_name=re.sub(r'[\s　]+','',child['data'].get('name',''))
        possible=[x for x in names if x and re.sub(r'[\s　]+','',x)!=actual_name]
        if possible:
            warnings.insert(0,'原文の氏名と選択した利用者が一致しない可能性があります。登録先を確認してください。')
        token=secrets.token_urlsafe(20)
        request.session['ocr_preview']={'token':token,'cid':cid,'expires':int(time.time())+1800}
        activity(request.state.request_id,user['id'],'support_text_analyze_preview',cid,
                 detail=f'fields={count},name_warning={bool(possible)}')
        return view(request,'support_form.html',child=child,previous=previous,form_data=data,
                    ocr_preview=True,ocr_kind='原文',ocr_token=token,ocr_count=count,ocr_warnings=warnings)
    except TextImportError as exc:
        activity(request.state.request_id,user['id'],'support_text_analyze_preview',cid,
                 status='failed',detail=exc.code)
        return view(request,'support_form.html',child=child,previous=previous,form_data={},
                    ocr_message=exc.message)

@app.post('/children/{cid}/support/new')
async def support_add(request:Request,cid:int):
    user=actor(request);child=get_child(cid)
    if not child:raise HTTPException(404)
    f=await checked_form(request)
    data=form_values(f,SUPPORT_FIELDS,20000)
    preview_token=str(f.get('ocr_preview_token',''))
    if preview_token:
        pending=request.session.get('ocr_preview') or {}
        if (pending.get('cid')!=cid or pending.get('token')!=preview_token
                or pending.get('expires',0)<int(time.time())
                or str(f.get('ocr_verified',''))!='yes'
                or any(str(f.get(k,''))!='yes' for k in
                       ('review_child_intentions','review_family_intentions','review_assessment'))):
            return view(request,'support_form.html',child=child,form_data=data,previous=latest_support(cid),
                        ocr_preview=True,ocr_token=preview_token,ocr_kind='原文',ocr_count=0,ocr_warnings=[],
                        message='原文照合の確認欄を確認してください。読み取りの有効期限が切れた場合は再解析してください。入力内容は保持しています。')
    private_draft=get_support_draft(cid,user['id'])
    # An imported working copy may not bypass the original source review.
    if (private_draft and private_draft['requires_review'] and not preview_token and
        (str(f.get('draft_review_verified',''))!='yes' or
         any(str(f.get(key,''))!='yes' for key in
             ('review_child_intentions','review_family_intentions','review_assessment')))):
        return view(request,'support_form.html',child=child,form_data=data,previous=latest_support(cid),
                    draft=private_draft,draft_needs_review=True,
                    message='PDF・文章から取り込んだ下書きは、本人の希望・保護者の意向・アセスメントの原文照合が必要です。')
    if not any(data.get(k) for k in SUPPORT_FIELDS if k not in ('period_start','period_end')):
        return view(request,'support_form.html',child=child,form_data=data,previous=None,
                    support_fields=SUPPORT_FIELDS,message='すべて未入力の場合は保存せず、利用者画面から活動案を生成できます。部分入力の場合は任意の1項目を入力してください。')
    try:sid,v=new_support(cid,data,user['id'])
    except sqlite3.Error as exc:
        error(request.state.request_id,user['id'],'new_support_version','SAVE_ERROR','個別支援計画を保存できませんでした。',exc)
        return view(request,'support_form.html',child=child,form_data=data,previous=latest_support(cid),
                    draft=private_draft,draft_needs_review=bool(private_draft and private_draft['requires_review']),
                    ocr_preview=bool(preview_token),ocr_token=preview_token,ocr_count=0,ocr_warnings=[],
                    message='保存できませんでした。入力内容を保持しています。受付番号：'+request.state.request_id)
    if preview_token: request.session.pop('ocr_preview',None)
    activity(request.state.request_id,user['id'],'new_support_version',sid,detail=f'version={v}')
    return go(f'/children/{cid}')

@app.get('/children/{cid}/support/{sid}')
async def support_show(request:Request,cid:int,sid:int):
    actor(request);child=get_child(cid);sup=get_support(sid)
    if not child or not sup or sup['child_id']!=cid:raise HTTPException(404)
    return view(request,'support_show.html',child=child,sup=sup)

# Curriculum editor recovery is request-scoped, not a draft or session record.
# Only known form fields are reflected into the authenticated, no-store page.
_SINGLE_EDITOR_FIELDS=('theme','group_size','edition','preferences','activity_place',
                       'available_materials','custom_activity','activity_mode','kind_code',
                       'duration','consent','after_generate')

def _editor_values(form,mode):
    keys=_SINGLE_EDITOR_FIELDS if mode=='single' else tuple(
        f'batch_{key}_{i}' for i in range(1,MAX_PLANS+1)
        for key in ('enabled',*BATCH_INPUT_FIELDS))
    if mode=='batch':keys=(*keys,'batch_consented')
    # Bound reflected input; ordinary inputs are preserved exactly, including whitespace.
    defaults={'activity_mode':'minecraft','kind_code':'other','duration':'45','after_generate':'detail'} if mode=='single' else {}
    return {key:str(form.get(key,defaults.get(key,'')))[:8000] for key in keys if key in form or key in defaults}

def _curriculum_editor(request,cid,sup,form,mode,message=None,errors=None,failed_rows=None):
    existing=[get_plan(x['id']) for x in plans_for_child(cid)[:40]]
    vals=_editor_values(form,mode)
    combine=[str(x) for x in form.getlist('combine_plan_ids')[:MAX_PLANS-1]]
    # Never put raw form values into logs, cookies or a draft table.
    return view(request,'generate.html',child=get_child(cid),sup=sup,
                recent_plans=[p for p in existing if p is not None],max_day_plans=MAX_PLANS,
                editor_mode=mode,editor_values=vals,editor_combine=combine,
                editor_errors=errors or {},editor_failed_rows=failed_rows or [],message=message)

class CurriculumInputError(ValueError):
    def __init__(self,message,*fields):
        super().__init__(message)
        self.fields=fields


@app.get('/children/{cid}/generate')
async def generate_page(request:Request,cid:int):
    actor(request);child=get_child(cid);sup=latest_support(cid)
    if not child:raise HTTPException(404)
    existing=[get_plan(x['id']) for x in plans_for_child(cid)[:40]]
    return view(request,'generate.html',child=child,sup=sup,
                recent_plans=[p for p in existing if p is not None],max_day_plans=MAX_PLANS)

@app.post('/children/{cid}/generate')
async def generate_post(request:Request,cid:int):
    user=actor(request);child=get_child(cid)
    if not child:raise HTTPException(404)
    sup=latest_support(cid)
    f=await checked_form(request)
    def recover(message,errors=None):
        return _curriculum_editor(request,cid,sup,f,'single',message,errors)
    if f.get('return_to_editor')=='yes':
        request.session.pop('ai_privacy_review',None)
        return recover(None)
    # Only navigation is changed; the curriculum generation, audit and AI privacy
    # confirmation remain identical for both choices.
    after_generate='day_flow' if f.get('after_generate')=='day_flow' else 'detail'
    # Combine newly generated activities with selected saved activities from
    # the same user profile. These IDs are navigation-only; never sent to AI.
    combine_raw=f.getlist('combine_plan_ids')
    if len(combine_raw)>MAX_PLANS-1:
        return recover(f'追加できる保存済み活動は最大{MAX_PLANS-1}件です。')
    combine_ids=[]
    for raw in combine_raw:
        if not re.fullmatch(r'[1-9]\d{0,9}',str(raw)):
            return recover('追加する保存済み活動を選び直してください。')
        other_id=int(raw)
        if other_id in combine_ids:
            return recover('同じ保存済み活動が重複しています。選択を確認してください。')
        other=get_plan(other_id)
        if not other or other['child_id']!=cid:
            raise HTTPException(403)
        combine_ids.append(other_id)
    if str(f.get('consent',''))!='yes':
        return recover('入力情報をAIに使用することについて、事業所内の承認を確認してください。',{'consent':'情報管理の確認欄にチェックしてください。'})
    text_keys=['theme','group_size','edition','preferences','activity_place','available_materials','custom_activity']
    too_long={key:'2000文字以内にしてください。' for key in text_keys if len(str(f.get(key,'')))>2000}
    if too_long:return recover('入力が長すぎます。赤い欄を確認してください。',too_long)
    data=form_values(f,text_keys,2000)
    mode=str(f.get('activity_mode','minecraft')).strip()
    kind=str(f.get('kind_code','other')).strip()
    if mode not in ACTIVITY_MODES:
        return recover('活動の種類を選び直してください。',{'activity_mode':'活動の種類を選択してください。'})
    if mode=='other' and kind not in OTHER_KINDS:
        return recover('Minecraft以外の活動ジャンルを選び直してください。',{'kind_code':'活動ジャンルを選び直してください。'})
    if mode=='other' and kind=='other' and not data['custom_activity']:
        return recover('「その他」を選んだ場合は活動ジャンル名を入力してください。',{'custom_activity':'活動ジャンル名を入力してください。'})
    data.update({'activity_mode':mode,'kind_code':kind})
    data.update(curriculum_context(data))
    data['completion']='propose'  # 不足データがあっても活動案を提案する
    try:duration=int(f.get('duration','45'))
    except ValueError:duration=0
    if not (15<=duration<=180):
        return recover('活動時間は15～180分で指定してください。',{'duration':'15〜180分の整数を入力してください。'})
    opts={**data,'duration':duration}
    provider=get_setting('provider','demo');model=get_setting('model','demo')
    # Preview/confirm applies to ALL external providers, including compatible gateways.
    # Session stores only a hash and nonce, never the raw/sanitized personal data.
    if provider!='demo':
        support_data=sup['data'] if sup else {}
        try:
            anonymous=build_minimal_payload(child['data'],support_data,opts)
            outgoing=check_minimal_payload(anonymous)
        except (ValueError,TypeError,KeyError):
            return recover('個人名・学校名を含まない安全な送信内容を作れないため、AI送信を中止しました。')
        digest=hashlib.sha256(json.dumps({
            'child_id':cid,'support_id':sup['id'] if sup else None,
            'provider':provider,'model':model,'options':opts,
            'anonymized':anonymous,
        },ensure_ascii=False,sort_keys=True).encode('utf-8')).hexdigest()
        approved=(str(f.get('privacy_approved',''))=='yes' and str(f.get('privacy_review_check',''))=='yes')
        saved=request.session.get('ai_privacy_review') or {}
        valid=(approved and saved.get('child_id')==cid and saved.get('digest')==digest
            and saved.get('nonce') and secrets.compare_digest(str(f.get('privacy_nonce','')),saved['nonce'])
            and int(saved.get('expires',0))>=int(time.time()))
        if not valid:
            nonce=secrets.token_urlsafe(24)
            request.session['ai_privacy_review']={'child_id':cid,'digest':digest,
                'nonce':nonce,'expires':int(time.time())+600}
            return view(request,'ai_privacy_preview.html',child=child,sup=sup,
                outgoing=json.dumps(anonymous,ensure_ascii=False,indent=2),
                opts=opts,editor_values=_editor_values(f,'single'),nonce=nonce,after_generate=after_generate,combine_ids=combine_ids,
                message='児童A・学校Aの仮表示と、2択・指差し・タイマーなどの具体的な支援方法を確認してください。元の氏名・学校名・自由記述・病歴・家庭事情は送信しません。')
        # One-use approval, even if the provider fails.
        request.session.pop('ai_privacy_review',None)
    try:
        generated=await generate(provider,model,child['data'],sup['data'] if sup else {},opts)
        generated=validate(generated)
        if sum(step['minutes'] for step in generated['steps'])!=duration:
            raise GenerationError('AI_DURATION','活動手順の時間の合計が設定した活動時間と一致しません。再生成してください。')
        if mode=='other' and re.search(r'minecraft|マインクラフト',generated['title'],flags=re.I):
            raise GenerationError('AI_CATEGORY','指定した「Minecraft以外」のジャンルと活動内容が一致しません。再生成してください。')
    except GenerationError as exc:
        error(request.state.request_id,user['id'],'ai_generate',exc.code,exc.display,exc)
        activity(request.state.request_id,user['id'],'ai_generate',cid,status='failed',detail=exc.code)
        return recover(exc.display)
    except Exception as exc:
        msg='AI生成を完了できませんでした。AI設定や接続を確認して再試行してください。'
        error(request.state.request_id,user['id'],'ai_generate','AI_ERROR',msg,exc)
        activity(request.state.request_id,user['id'],'ai_generate',cid,status='failed',detail='AI_ERROR')
        return recover(msg)
    # 既存の正式目標に一致しないAIの言い換えは「原文ではない」と明示する。
    support_data=sup['data'] if sup else {}
    source_text='\n'.join(str(v or '') for v in support_data.values())
    unknown_goals=[]
    for g in generated['goal_links']:
        stated=str(g.get('source_goal','')).strip()
        if sup and stated and stated not in source_text and stated != '支援目標が未入力':
            unknown_goals.append(stated[:90])
            g['source_goal']='【原文との一致未確認・AI案】'+stated
    if sup:
        for goal_key,label in [('short_goal','短期目標'),('long_goal','長期目標')]:
            literal=support_data.get(goal_key,'').strip()
            if literal and not any(literal in x.get('source_goal','') for x in generated['goal_links']):
                generated['goal_links'].append({'source_goal':f'【{label}・原文】{literal}',
                    'program_link':'AIが具体的な対応を示していないため、職員が関連を記入してください。',
                    'check':'実施前に個別支援計画と照合し、整合性を確認してください。'})
    if unknown_goals:
        generated['note']+='\n注意：一部のAIが示した目標表現は個別支援計画の原文に一致しません。元の資料と照合してください。'
    generated=attach_completion_metadata(generated,child['data'],support_data,opts,has_support=bool(sup))
    generated['activity_place']=data['activity_place']
    generated['available_materials']=data['available_materials']
    try:
        pid=add_plan(cid,sup['id'] if sup else None,generated,provider,model,user['id'])
    except sqlite3.Error as exc:
        msg='活動を保存できませんでした。管理者に確認して再試行してください。'
        error(request.state.request_id,user['id'],'ai_generate','SAVE_ERROR',msg,exc)
        return recover(msg)
    activity(request.state.request_id,user['id'],'ai_generate',pid,status='success',
             detail=f'provider={provider},category={mode}/{kind},support={sup["id"] if sup else "none"},missing={len(generated["missing_inputs"])}')
    if after_generate=='day_flow':
        if combine_ids:
            args='&'.join(f'plan_ids={other_id}' for other_id in [pid]+combine_ids)
            return go(f'/children/{cid}/day-flow?{args}')
        return go(f'/plans/{pid}/day-flow')
    return go(f'/plans/{pid}')

# v2.23: generate multiple NEW curricula in one action, without depending on saved plans.
# Every selected activity is validated independently; no DB writes occur until
# all AI calls and output checks finish. One privacy confirmation covers the
# full, checksum-bound batch. Only approved minimal payloads reach AI providers.
BATCH_FIELDS=('theme','group_size','edition','preferences','activity_place',
              'available_materials','custom_activity')
BATCH_INPUT_FIELDS={
    'mode':'activity_mode','kind':'kind_code','theme':'theme','duration':'duration',
    'group_size':'group_size','edition':'edition','preferences':'preferences',
    'place':'activity_place','materials':'available_materials','custom':'custom_activity',
}


def _batch_editor(request,cid,sup,**ctx):
    existing=[get_plan(x['id']) for x in plans_for_child(cid)[:40]]
    return view(request,'generate.html',child=get_child(cid),sup=sup,
                recent_plans=[p for p in existing if p is not None],max_day_plans=MAX_PLANS,**ctx)


def _batch_options(form):
    """Parse only whitelisted numbered fields; reject invalid/oversized input."""
    enabled=[]
    all_posted={}
    for n in range(1,MAX_PLANS+1):
        prefix=f'batch_'
        selected=str(form.get(f'{prefix}enabled_{n}',''))
        if selected not in ('','yes'):
            raise CurriculumInputError(f'{n}番目の活動選択が不正です。',f'batch_enabled_{n}')
        if selected!='yes':continue
        data={}
        all_posted[f'{prefix}enabled_{n}']='yes'
        for suffix,key in BATCH_INPUT_FIELDS.items():
            raw=str(form.get(f'{prefix}{suffix}_{n}','')).strip()
            if len(raw)>2000:
                raise CurriculumInputError(f'{n}番目の入力が長すぎます。',f'batch_{suffix}_{n}')
            data[key]=raw
            all_posted[f'{prefix}{suffix}_{n}']=raw
        mode=data['activity_mode']
        kind=data['kind_code']
        if mode not in ACTIVITY_MODES:
            raise CurriculumInputError(f'{n}番目の活動の種類を確認してください。',f'batch_mode_{n}')
        if mode=='other' and kind not in OTHER_KINDS:
            raise CurriculumInputError(f'{n}番目の活動ジャンルを選び直してください。',f'batch_kind_{n}')
        if mode=='other' and kind=='other' and not data['custom_activity']:
            raise CurriculumInputError(f'{n}番目の「その他」の活動名を入力してください。',f'batch_custom_{n}')
        try:duration=int(data.pop('duration'))
        except (ValueError,TypeError):duration=0
        if not 15<=duration<=180:
            raise CurriculumInputError(f'{n}番目の活動時間は15～180分にしてください。',f'batch_duration_{n}')
        data.update(curriculum_context(data))
        data['completion']='propose'
        data['duration']=duration
        enabled.append(data)
    if not 2<=len(enabled)<=MAX_PLANS:
        raise CurriculumInputError(f'新しく生成する活動を2～{MAX_PLANS}件選択してください。','batch-selection-status')
    if sum(d['duration'] for d in enabled)>MAX_TOTAL:
        raise CurriculumInputError(f'1日の活動時間の合計は{MAX_TOTAL}分以下にしてください。',*(f'batch_duration_{n}' for n in range(1,MAX_PLANS+1) if form.get(f'batch_enabled_{n}')=='yes'))
    return enabled,all_posted


def _finalize_batch_plan(generated,child,sup,opts):
    """Preserve the single-generation goal checks, completion metadata and notes."""
    support_data=sup['data'] if sup else {}
    source_text='\n'.join(str(v or '') for v in support_data.values())
    unknown=[]
    for goal in generated['goal_links']:
        stated=str(goal.get('source_goal','')).strip()
        if sup and stated and stated not in source_text and stated!='支援目標が未入力':
            unknown.append(stated[:90])
            goal['source_goal']='【原文との一致未確認・AI案】'+stated
    if sup:
        for key,label in (('short_goal','短期目標'),('long_goal','長期目標')):
            literal=support_data.get(key,'').strip()
            if literal and not any(literal in x.get('source_goal','') for x in generated['goal_links']):
                generated['goal_links'].append({
                    'source_goal':f'【{label}・原文】{literal}',
                    'program_link':'AIが具体的な対応を示していないため、職員が関連を記入してください。',
                    'check':'実施前に個別支援計画と照合し、整合性を確認してください。'})
    if unknown:
        generated['note']+='\n注意：一部のAIが示した目標表現は個別支援計画の原文に一致しません。元の資料と照合してください。'
    generated=attach_completion_metadata(generated,child['data'],support_data,opts,
                                          has_support=bool(sup))
    generated['activity_place']=opts['activity_place']
    generated['available_materials']=opts['available_materials']
    return generated


@app.post('/children/{cid}/generate-batch')
async def generate_batch_post(request:Request,cid:int):
    user=actor(request)
    child=get_child(cid)
    if not child:raise HTTPException(404)
    sup=latest_support(cid)
    f=await checked_form(request)
    def recover(message,errors=None,failed_rows=None):
        return _curriculum_editor(request,cid,sup,f,'batch',message,errors,failed_rows)
    if f.get('return_to_editor')=='yes':
        request.session.pop('batch_ai_privacy_review',None)
        return recover(None)
    if str(f.get('batch_consented',''))!='yes':
        msg='複数活動を生成する前に、情報管理の確認欄をチェックしてください。'
        return recover(msg,{'batch_consented':msg})
    try:
        options,posted=_batch_options(f)
    except CurriculumInputError as exc:
        return recover(str(exc),{key:str(exc) for key in exc.fields})
    except ValueError:
        return recover('活動の入力内容を確認してください。')
    selected_rows=[n for n in range(1,MAX_PLANS+1) if f.get(f'batch_enabled_{n}')=='yes']
    posted['batch_consented']='yes'
    provider=get_setting('provider','demo')
    model=get_setting('model','demo')
    support_data=sup['data'] if sup else {}
    # Every activity receives its OWN minimal payload. The choice order is
    # preserved, but names, original goals, themes and locations never go out.
    if provider!='demo':
        try:
            payloads=[build_minimal_payload(child['data'],support_data,opt) for opt in options]
            anonymized=[check_minimal_payload(payload) for payload in payloads]
        except (ValueError,TypeError,KeyError):
            return recover('安全なAI送信内容を作成できなかったため送信を中止しました。')
        digest=hashlib.sha256(json.dumps({
            'child_id':cid,'support_id':sup['id'] if sup else None,
            'provider':provider,'model':model,'options':options,'anonymized':payloads,
        },ensure_ascii=False,sort_keys=True).encode('utf-8')).hexdigest()
        approved=(str(f.get('batch_privacy_approved',''))=='yes' and
                  str(f.get('batch_privacy_review_check',''))=='yes')
        prev=request.session.get('batch_ai_privacy_review') or {}
        allowed=(approved and prev.get('cid')==cid and prev.get('digest')==digest
                 and prev.get('nonce') and
                 secrets.compare_digest(str(f.get('batch_privacy_nonce','')),prev['nonce'])
                 and int(prev.get('expires',0))>=int(time.time()))
        if not allowed:
            nonce=secrets.token_urlsafe(24)
            request.session['batch_ai_privacy_review']={
                'cid':cid,'digest':digest,'nonce':nonce,'expires':int(time.time())+600}
            return view(request,'batch_privacy_preview.html',child=child,
                        outgoing_list=anonymized,payload_fields=_editor_values(f,'batch'),nonce=nonce,
                        count=len(options),
                        message='すべての活動の外部AI送信内容を個別に確認してください。')
        # A one-time approval must not be reusable on failure or replay.
        request.session.pop('batch_ai_privacy_review',None)
    semaphore=asyncio.Semaphore(2)

    async def one_plan(number:int,opt:dict):
        async with semaphore:
            gen=validate(await generate(provider,model,child['data'],support_data,opt))
            duration=opt['duration']
            if sum(step['minutes'] for step in gen['steps'])!=duration:
                raise GenerationError('AI_DURATION',f'{number}番目の活動手順の合計時間が一致しません。')
            if opt['activity_mode']=='other' and re.search(r'minecraft|マインクラフト',gen['title'],re.I):
                raise GenerationError('AI_CATEGORY',f'{number}番目の活動ジャンルと生成内容が一致しません。')
            return _finalize_batch_plan(gen,child,sup,opt)

    # Even if one generation fails, wait until all have finished and do not
    # save any incomplete batch. This also prevents a delayed background write.
    results=await asyncio.gather(*(one_plan(selected_rows[i],opt) for i,opt in enumerate(options)),
                                 return_exceptions=True)
    for idx,result in enumerate(results):
        if isinstance(result,BaseException):
            if isinstance(result,GenerationError):
                code,display=result.code,result.display
            else:
                code,display='BATCH_ERROR','活動を生成できませんでした。入力・AI設定を確認してください。'
            error(request.state.request_id,user['id'],'ai_generate_batch',code,display,result)
            activity(request.state.request_id,user['id'],'ai_generate_batch',cid,
                     status='failed',detail=f'item={idx+1};code={code}')
            return recover(f'{selected_rows[idx]}番目の活動生成に失敗しました。保存はしていません。{display}',failed_rows=[selected_rows[idx]])
    total_steps=sum(len(p['steps']) for p in results)
    if total_steps>MAX_STEPS:
        return recover('活動の手順が多すぎます。件数を減らして生成してください。')
    # Atomic batch write: DB failures cannot leave a half-created daily plan.
    try:
        ids=add_plans_batch(cid,sup['id'] if sup else None,results,provider,model,user['id'])
    except sqlite3.Error as exc:
        msg='活動を保存できませんでした。保存はしていません。管理者に確認して再試行してください。'
        error(request.state.request_id,user['id'],'ai_generate_batch','SAVE_ERROR',msg,exc)
        return recover(msg)
    for n,(opt,pid) in enumerate(zip(options,ids),1):
        activity(request.state.request_id,user['id'],'ai_generate',pid,status='success',
                 detail=f'batch={n}/{len(options)},provider={provider},category={opt["activity_mode"]}/{opt["kind_code"]}')
    # One redirect, all the NEW curricula preselected in input order.
    from urllib.parse import urlencode
    return go(f'/children/{cid}/day-flow?'+urlencode([('plan_ids',str(pid)) for pid in ids]))


@app.get('/plans/{pid}')
async def plan_page(request:Request,pid:int):
    actor(request);plan=get_plan(pid)
    if not plan:raise HTTPException(404)
    return view(request,'plan.html',plan=plan,child=get_child(plan['child_id']),
                sup=get_support(plan['support_id']),records=plan_records(pid))

LIST_KEYS=['objectives','materials','accommodations','child_choices','safety','observations','basic_activities']
STR_KEYS=['title','overview','family_support','transition_support','community_support','note']

@app.get('/plans/{pid}/edit')
async def plan_edit_page(request:Request,pid:int):
    actor(request);p=get_plan(pid)
    if not p:raise HTTPException(404)
    return view(request,'plan_edit.html',plan=p,child=get_child(p['child_id']),
                list_keys=LIST_KEYS,str_keys=STR_KEYS)

@app.post('/plans/{pid}/edit')
async def plan_edit_post(request:Request,pid:int):
    user=actor(request);p=get_plan(pid)
    if not p:raise HTTPException(404)
    f=await checked_form(request);data=json.loads(json.dumps(p['data']))
    note=str(f.get('review_note','')).strip()[:5000]
    minutes_errors={}
    def recover(message):
        return view(request,'plan_edit.html',plan={**p,'data':data,'review_note':note},child=get_child(p['child_id']),
                    list_keys=LIST_KEYS,str_keys=STR_KEYS,minutes_errors=minutes_errors,message=message)
    for k in STR_KEYS:data[k]=str(f.get(k,'')).strip()[:8000]
    for k in LIST_KEYS:data[k]=[s.strip() for s in str(f.get(k,'')).splitlines() if s.strip()][:100]
    for i,x in enumerate(data['steps']):
        for key in ['phase','child_action','staff_support','evaluation']:
            x[key]=str(f.get(f'step_{i}_{key}',x.get(key,''))).strip()[:6000]
        try:x['minutes']=int(f.get(f'step_{i}_minutes',x.get('minutes',0)))
        except (ValueError,TypeError):
            minutes_errors[i]=str(f.get(f'step_{i}_minutes',''))[:40]
        else:
            if x['minutes']<0:minutes_errors[i]=str(x['minutes'])
    for i,x in enumerate(data['domains']):
        for key in ['weight','reason','activity','assessment']:
            x[key]=str(f.get(f'domain_{i}_{key}',x.get(key,''))).strip()[:6000]
    for i,x in enumerate(data['goal_links']):
        for key in ['source_goal','program_link','check']:
            x[key]=str(f.get(f'goal_{i}_{key}',x.get(key,''))).strip()[:6000]
    if minutes_errors:return recover('活動手順の時間を0以上の整数で入力してください。')
    try:validate(data)
    except GenerationError as exc:return recover(exc.display)
    try:save_plan(pid,data,note)
    except sqlite3.Error as exc:
        error(request.state.request_id,user['id'],'revise_plan','SAVE_ERROR','活動を保存できませんでした。',exc)
        return recover('保存できませんでした。入力内容を保持しています。受付番号：'+request.state.request_id)
    activity(request.state.request_id,user['id'],'revise_plan',pid)
    return go(f'/plans/{pid}')

@app.post('/plans/{pid}/approve')
async def plan_approve(request:Request,pid:int):
    user=actor(request,('admin','reviewer'));f=await checked_form(request)
    p=get_plan(pid)
    if not p:raise HTTPException(404)
    sup=get_support(p['support_id']) if p['support_id'] else None
    if not sup:
        return view(request,'message.html',message='個別支援計画が未登録のため、確認済みにできません。計画を登録し、活動案を再生成してください。')
    if p['provider']=='demo':
        return view(request,'message.html',message='デモモードで作った案は確認済みにできません。AI接続後に生成した案を確認してください。')
    if not (sup['data'].get('short_goal','').strip() or sup['data'].get('long_goal','').strip()):
        return view(request,'message.html',message='個別支援計画の目標が未入力のため、確認済みにできません。正式な目標を確認してから再生成してください。')
    if p['data'].get('missing_inputs') and f.get('review_missing')!='yes':
        return view(request,'message.html',message='未入力項目の確認チェックが必要です。内容を確認し、計画画面でチェックしてから再実行してください。')
    approve_plan(pid,user['id'])
    activity(request.state.request_id,user['id'],'approve_plan',pid)
    return go(f'/plans/{pid}')

@app.post('/plans/{pid}/records')
async def add_execution(request:Request,pid:int):
    user=actor(request);p=get_plan(pid)
    if not p:raise HTTPException(404)
    f=await checked_form(request)
    data=form_values(f,['participation','observed','assessment','next_action'],6000)
    on=str(f.get('observed_on','')).strip()
    try:date.fromisoformat(on)
    except ValueError:raise HTTPException(400)
    rid=add_record(pid,user['id'],on,data)
    activity(request.state.request_id,user['id'],'add_execution_record',rid)
    return go(f'/plans/{pid}')

def _day_flow_editor(request:Request,p:dict,chosen_ids:list[int],form=None,message=None):
    """Render one shared editor with safe, ordered, pre-selected curricula."""
    cid=p['child_id']
    candidate_ids=list(dict.fromkeys([*chosen_ids,p['id'],*[x['id'] for x in plans_for_child(cid)]]))[:40]
    candidates=[get_plan(x) for x in candidate_ids]
    candidates=[x for x in candidates if x is not None and x['child_id']==cid]
    # Reflect only known fields in this authenticated response, not in storage.
    values={}
    if form is not None:
        allowed={'event_date','start_time','location','audience','child_view','child_heading','child_message',
                 'child_show_name','child_review','staff_notes','shared_title','agency_notes','share_review'}
        for pos in ('before','after'):
            for i in range(4):
                allowed.update(f'{pos}_{i}_{field}' for field in ('phase','minutes','child_action','staff_support','handoff','child_label'))
        for item in candidates:
            pid=item['id']
            allowed.update((f'include_{pid}',f'order_{pid}',f'child_plan_{pid}_label'))
            allowed.update(f'between_{pid}_{field}' for field in ('phase','minutes','child_action','staff_support','handoff','child_label'))
            for i in range(len(item['data'].get('steps',[]))):
                allowed.update(f'plan_{pid}_source_{i}_{field}' for field in ('phase','minutes','child_action','staff_support','evaluation','child_label'))
        values={k:str(form.get(k,''))[:3000] for k in allowed if k in form}
    return view(request,'day_flow.html',plan=p,child=get_child(cid),recovery_values=values,recovery_active=form is not None,message=message,
                candidate_plans=candidates,max_day_plans=MAX_PLANS,
                preselected_ids=chosen_ids,
                selected_order={plan_id:idx+1 for idx,plan_id in enumerate(chosen_ids)},
                more_plans=len(plans_for_child(cid))>40,
                steps_minutes=sum(int(x.get('minutes',0)) for x in p['data'].get('steps',[])))


@app.get('/children/{cid}/day-flow')
async def child_day_flow_selection(request:Request,cid:int):
    """Start a single day with multiple saved curricula selected on builder screen."""
    actor(request)
    child=get_child(cid)
    if not child:raise HTTPException(404)
    values=request.query_params.getlist('plan_ids')
    if not 1<=len(values)<=MAX_PLANS:
        return view(request,'message.html',message=f'同じ利用者のカリキュラムを1～{MAX_PLANS}件選んでください。')
    chosen=[]
    for raw in values:
        if not re.fullmatch(r'[1-9]\d{0,9}',raw):
            raise HTTPException(400)
        plan_id=int(raw)
        if plan_id in chosen:raise HTTPException(400)
        item=get_plan(plan_id)
        if not item or item['child_id']!=cid:
            raise HTTPException(403)
        chosen.append(plan_id)
    anchor=get_plan(chosen[0])
    return _day_flow_editor(request,anchor,chosen)



# Read-only completed fictional snapshots; no new draft or approval workflow.
def _demo_day_snapshot(cid):
    child=get_child(cid)
    if not child or not re.fullmatch(r'DEMO-00[1-9]|DEMO-010',child['code']) or not child['data'].get('name','').endswith('【テスト】'):
        raise HTTPException(404)
    for summary in plans_for_child(cid):
        if summary['provider']!='demo' or summary['model']!='ryoiku-fictional-day-v1':continue
        anchor=get_plan(summary['id'])
        snap=anchor['data'].get('demo_day_flow')
        if not isinstance(snap,dict) or snap.get('marker')!='ryoiku-fictional-day-v1':continue
        ids=snap.get('plan_ids',[])
        if not isinstance(ids,list) or len(ids)!=2 or len(set(ids))!=2 or ids[0]!=anchor['id']:continue
        plans=[get_plan(pid) for pid in ids]
        if any(not p or p['child_id']!=cid or p['provider']!='demo' or p['model']!='ryoiku-fictional-day-v1' or p['data'].get('demo_fixture')!='ryoiku-fictional-day-v1' for p in plans):continue
        if snap.get('staff',{}).get('audience')!='staff' or snap.get('child',{}).get('audience')!='child':continue
        return child,anchor,plans,snap
    return child,None,[],None

@app.get('/children/{cid}/demo-day-flow')
async def demo_day_flow_page(request:Request,cid:int):
    actor(request)
    child,anchor,plans,snap=_demo_day_snapshot(cid)
    return view(request,'demo_day_flow.html',child=child,anchor=anchor,plans=plans,snapshot=snap)

@app.get('/children/{cid}/demo-day-flow/pdf/{audience}')
async def demo_day_flow_pdf(request:Request,cid:int,audience:str):
    actor(request)
    if audience not in ('staff','child'):raise HTTPException(404)
    child,anchor,plans,snap=_demo_day_snapshot(cid)
    if not snap:raise HTTPException(404)
    full={**anchor,'_support':get_support(anchor['support_id']),'_day_plans':plans}
    flow=snap[audience]
    try:
        output=(make_flow_pdf if audience=='staff' else make_child_flow_pdf)(full,child,flow)
    except FlowError as exc:
        return view(request,'message.html',message=str(exc))
    return StreamingResponse(output,media_type='application/pdf',
        headers={'Content-Disposition':f'attachment; filename="fictional_demo_{cid}_{audience}.pdf"','Cache-Control':'no-store'})

@app.get('/plans/{pid}/day-flow')
async def day_flow_page(request:Request,pid:int):
    actor(request)
    p=get_plan(pid)
    if not p:raise HTTPException(404)
    return _day_flow_editor(request,p,[pid])

@app.post('/plans/{pid}/day-flow/export/{fmt}')
async def day_flow_export(request:Request,pid:int,fmt:str):
    user=actor(request);p=get_plan(pid)
    if not p:raise HTTPException(404)
    if fmt not in ('pdf','docx','xlsx'):raise HTTPException(404)
    f=await checked_form(request)
    # Only explicitly selected plans belonging to the same active child can be combined.
    selected_ids=set()
    for key in f.keys():
        m=re.fullmatch(r'include_(\d+)',str(key))
        if m:selected_ids.add(int(m.group(1)))
    selected=[]
    for other_id in selected_ids:
        item=get_plan(other_id)
        if not item or item['child_id']!=p['child_id']:
            raise HTTPException(403)
        selected.append(item)
    chosen=sorted(selected_ids,key=lambda x: (int(str(f.get(f'order_{x}',''))) if re.fullmatch(r'[1-8]',str(f.get(f'order_{x}',''))) else 99,x))
    def recover(message):
        return _day_flow_editor(request,p,chosen,form=f,message=message)
    if len(selected_ids)>MAX_PLANS:
        return recover(f'カリキュラムは最大{MAX_PLANS}件まで選択できます。')
    try:flow=parse_multi_input(selected,f,pid)
    except FlowError as exc:
        return recover(str(exc))
    c=get_child(p['child_id']);s=get_support(p['support_id']) if p['support_id'] else None
    full_plan=dict(p);full_plan['_support']=s;full_plan['_day_plans']=sorted(selected,
                      key=lambda x:next((i for i,t in enumerate(flow['selected_plans']) if t['id']==x['id']),99))
    try:
        if flow['audience']=='child':
            output={'pdf':make_child_flow_pdf,'docx':make_child_flow_docx,'xlsx':make_child_flow_xlsx}[fmt](full_plan,c,flow)
        else:
            output={'pdf':make_flow_pdf,'docx':make_flow_docx,'xlsx':make_flow_xlsx}[fmt](full_plan,c,flow)
    except FlowError as exc:
        return recover(str(exc))
    except Exception as exc:
        error(request.state.request_id,user['id'],'day_flow_export','EXPORT',
              '1日の支援の流れの生成に失敗しました。',exc)
        return recover('帳票生成に失敗しました。入力内容を保持しています。受付番号：'+request.state.request_id)
    activity(request.state.request_id,user['id'],'export_day_flow',pid,
             detail='format='+fmt+';audience='+flow['audience']+';plans='+str(len(selected)))
    media={'pdf':'application/pdf','docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
           'xlsx':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}[fmt]
    return StreamingResponse(output,media_type=media,
       headers={'Content-Disposition':f'attachment; filename="daily_support_flow_{pid}_{flow["audience"]}.{fmt}"',
                'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

@app.get('/plans/{pid}/export/{fmt}')
async def plan_export(request:Request,pid:int,fmt:str):
    user=actor(request)
    p=get_plan(pid)
    if not p:raise HTTPException(404)
    if fmt not in ('pdf','docx','xlsx'):raise HTTPException(404)
    c=get_child(p['child_id']);s=get_support(p['support_id'])
    try:
        data={'pdf':make_pdf,'docx':make_docx,'xlsx':make_xlsx}[fmt](p,c,s)
    except Exception as exc:
        error(request.state.request_id,user['id'],'export','EXPORT',
              'ファイル作成に失敗しました。開発者に受付番号をお知らせください。',exc)
        return view(request,'message.html',message='出力に失敗しました。管理者に受付番号をお伝えください。',
                    request_id=request.state.request_id)
    activity(request.state.request_id,user['id'],'export_plan',pid,detail=fmt)
    media={'pdf':'application/pdf','docx':'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
           'xlsx':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}[fmt]
    disposition='inline' if fmt=='pdf' and request.query_params.get('view')=='1' else 'attachment'
    return StreamingResponse(data,media_type=media,
             headers={'Content-Disposition':f'{disposition}; filename="curriculum_plan_{pid}.{fmt}"',
                      'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

@app.get('/admin/settings')
async def settings_page(request:Request):
    actor(request,('admin',))
    return view(request,'settings.html',providers=PROVIDERS,
                saved_models={p:get_setting('model_'+p,'') for p in PROVIDERS},
                key_status={p:ai_credential_status(p) for p in PROVIDERS})

@app.post('/admin/settings')
async def settings_post(request:Request):
    user=actor(request,('admin',));f=await checked_form(request)
    provider=str(f.get('provider','')).strip()
    model=str(f.get('model','')).strip()
    api_key=str(f.get('api_key','')).strip()
    clear_key=str(f.get('clear_key',''))=='yes'
    message=None
    if provider not in PROVIDERS or not re.fullmatch(r'[\w.\-:/]{2,120}',model):
        message='提供元またはモデル名が正しくありません。'
    elif provider=='gemini' and not re.fullmatch(r'[A-Za-z0-9_.-]{2,100}',model):
        message='Geminiのモデル名には英数字・ハイフン・ピリオド・アンダーバーを使用してください。'
    elif api_key and clear_key:
        message='APIキーの登録と削除は同時に行えません。'
    elif len(api_key)>4096:
        message='APIキーが長すぎます。'
    elif (api_key or clear_key) and not PROVIDERS[provider]['env']:
        message='このAI提供元にはAPIキー設定がありません。'
    if message:
        return view(request,'settings.html',providers=PROVIDERS,
                    saved_models={p:get_setting('model_'+p,'') for p in PROVIDERS},
                    key_status={p:ai_credential_status(p) for p in PROVIDERS},message=message)
    try:
        if api_key:
            set_ai_credential(provider,api_key)
        if clear_key:
            delete_ai_credential(provider)
    except ValueError as exc:
        return view(request,'settings.html',providers=PROVIDERS,
                    saved_models={p:get_setting('model_'+p,'') for p in PROVIDERS},
                    key_status={p:ai_credential_status(p) for p in PROVIDERS},message=str(exc))
    # 提供元ごとに前回のモデル名を保存する（既存グローバル設定も維持）。
    set_setting('model_'+provider,model)
    set_setting('provider',provider);set_setting('model',model)
    # ログに秘密や生成内容は記録しない。
    if api_key or clear_key:
        activity(request.state.request_id,user['id'],'ai_key_change',detail=f'provider={provider},action={"set" if api_key else "clear"}')
    activity(request.state.request_id,user['id'],'settings_model_change',detail=f'provider={provider},model={model}')
    return go('/admin/settings')

@app.get('/admin/users')
async def users_page(request:Request):
    actor(request,('admin',))
    return view(request,'users.html',users=list_users())

@app.post('/admin/users')
async def users_post(request:Request):
    user=actor(request,('admin',));f=await checked_form(request)
    username=str(f.get('username','')).strip();password=str(f.get('password',''))
    role=str(f.get('role','staff'))
    if not re.fullmatch(r'[A-Za-z0-9_.-]{3,50}',username) or not (12<=len(password)<=256) or role not in ('admin','reviewer','staff'):
        return view(request,'users.html',users=list_users(),message='ユーザー名は英数字等で3～50文字、パスワードは12～256文字にしてください。')
    try:create_user(username,password,role)
    except sqlite3.IntegrityError:
        return view(request,'users.html',users=list_users(),message='そのユーザー名は使用済みです。')
    activity(request.state.request_id,user['id'],'create_user',detail=role)
    return go('/admin/users')

@app.post('/admin/users/{target_id}/role')
async def user_role_post(request:Request,target_id:int):
    admin=actor(request,('admin',));f=await checked_form(request)
    if admin['id']==target_id:
        return view(request,'users.html',users=list_users(),message='自分自身の権限は変更できません。別の管理者が操作してください。')
    role=str(f.get('role',''))
    try:change_user_role(target_id,role)
    except ValueError as exc:return view(request,'users.html',users=list_users(),message=str(exc))
    activity(request.state.request_id,admin['id'],'change_user_role',resource_id=target_id,detail=role)
    return go('/admin/users')

@app.post('/admin/users/{target_id}/status')
async def user_status_post(request:Request,target_id:int):
    admin=actor(request,('admin',));f=await checked_form(request)
    if admin['id']==target_id:
        return view(request,'users.html',users=list_users(),message='自分自身のアカウントは停止できません。')
    active=str(f.get('active',''))
    if active not in ('0','1'):raise HTTPException(400)
    try:change_user_status(target_id,active=='1')
    except ValueError as exc:return view(request,'users.html',users=list_users(),message=str(exc))
    activity(request.state.request_id,admin['id'],'change_user_status',resource_id=target_id,detail='enabled' if active=='1' else 'disabled')
    return go('/admin/users')

@app.post('/admin/users/{target_id}/password')
async def user_password_post(request:Request,target_id:int):
    admin=actor(request,('admin',));f=await checked_form(request)
    password=str(f.get('password',''))
    try:reset_user_password(target_id,password)
    except ValueError as exc:return view(request,'users.html',users=list_users(),message=str(exc))
    activity(request.state.request_id,admin['id'],'reset_user_password',resource_id=target_id,status='success')
    if target_id==admin['id']:
        request.session.clear()
        return go('/login')
    return go('/admin/users')

LOG_FILES={'activity':'activity.csv','errors':'errors.csv'}

def filter_log_rows(kind, date_from='',date_to='',keyword='',status_filter='',limit=None):
    filename=LOG_FILES[kind]
    path=LOG_DIR/filename
    if not path.exists():return []
    if date_from and (not re.fullmatch(r'\d{4}-\d{2}-\d{2}',date_from) or not _valid_iso(date_from)):
        raise HTTPException(400)
    if date_to and (not re.fullmatch(r'\d{4}-\d{2}-\d{2}',date_to) or not _valid_iso(date_to)):
        raise HTTPException(400)
    if len(keyword)>100:raise HTTPException(400)
    needle=keyword.casefold()
    collection=deque(maxlen=limit) if limit else []
    with path.open('r',encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f):
            ds=row.get('timestamp_utc','')[:10]
            if date_from and ds<date_from:continue
            if date_to and ds>date_to:continue
            if status_filter and row.get('status','')!=status_filter:continue
            if needle and not any(needle in str(v).casefold() for v in row.values()):continue
            collection.append(row)
    return list(collection)

def _valid_iso(s):
    try: date.fromisoformat(s); return True
    except ValueError: return False

def log_filters(request:Request):
    q=request.query_params
    kind=q.get('kind','activity')
    if kind not in LOG_FILES:raise HTTPException(400)
    start=q.get('from','');end=q.get('to','');keyword=q.get('q','').strip()
    status_filter=q.get('status','')
    if status_filter not in ('','ok','success','failed','error'):raise HTTPException(400)
    return kind,start,end,keyword,status_filter

@app.get('/admin/logs')
async def logs_page(request:Request):
    actor(request,('admin',))
    kind,start,end,keyword,status_filter=log_filters(request)
    rows=filter_log_rows(kind,start,end,keyword,status_filter,limit=100)[::-1]
    return view(request,'logs.html',kind=kind,rows=rows,date_from=start,date_to=end,query=keyword,status_filter=status_filter)

@app.get('/admin/logs/download')
async def logs_download(request:Request):
    user=actor(request,('admin',))
    kind,start,end,keyword,status_filter=log_filters(request)
    fields={'activity':['timestamp_utc','request_id','user_id','action','resource_id','status','detail'],
            'errors':['timestamp_utc','request_id','user_id','action','error_code','user_message','technical_type','trace_location','technical_summary']}[kind]
    rows=filter_log_rows(kind,start,end,keyword,status_filter,limit=None)
    result=StringIO();writer=csv.DictWriter(result,fieldnames=fields,extrasaction='ignore');writer.writeheader()
    for row in rows:
        writer.writerow({k:("'"+v if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r','\n')) else v) for k,v in row.items()})
    raw=result.getvalue().encode('utf-8-sig')
    activity(request.state.request_id,user['id'],'download_log',status='success',detail=f'{kind},records={len(rows)}')
    return StreamingResponse(BytesIO(raw),media_type='text/csv; charset=utf-8',headers={
        'Content-Disposition':f'attachment; filename="ryoiku_{kind}_filtered.csv"',
        'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

@app.get('/admin/logs/archive.zip')
async def logs_archive(request:Request):
    user=actor(request,('admin',))
    buf=BytesIO()
    with ZipFile(buf,'w',ZIP_DEFLATED) as z:
        for name in LOG_FILES.values():
            path=LOG_DIR/name
            if path.is_file():z.write(path,arcname=name)
    buf.seek(0)
    activity(request.state.request_id,user['id'],'download_all_logs',status='success')
    return StreamingResponse(buf,media_type='application/zip',headers={
        'Content-Disposition':'attachment; filename="ryoiku_audit_logs.zip"',
        'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

@app.get('/admin/logs/{name}')
async def logs_export_legacy(request:Request,name:str):
    """旧バージョンとのURL互換（個別CSV）。"""
    user=actor(request,('admin',))
    if name not in LOG_FILES.values():raise HTTPException(404)
    path=LOG_DIR/name
    if not path.exists():raise HTTPException(404)
    activity(request.state.request_id,user['id'],'download_log',status='success',detail=name)
    return StreamingResponse(BytesIO(path.read_bytes()),media_type='text/csv; charset=utf-8',headers={
        'Content-Disposition':f'attachment; filename="{name}"', 'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
