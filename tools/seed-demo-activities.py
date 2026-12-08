#!/usr/bin/env python3
"""Populate completed fictional demo curricula and saved daily-flow snapshots, LAN only."""
import argparse, os, re, json, tempfile, secrets, runpy
from pathlib import Path
from io import BytesIO
ACTIVITIES = json.loads(r'''[
  [
    [
      "communication_cards",
      "気持ちカードで伝える",
      "気持ちカードを選び、困りごとを伝える",
      "カードと二択を提示し、返答を待つ",
      "選んだカードと援助要請を記録",
      "気持ちカード、絵カード"
    ],
    [
      "drawing",
      "絵で気持ちを表す",
      "好きな色で気持ちを描き、作品を示す",
      "画材選択と休憩を保障する",
      "表現方法と希望を記録",
      "色鉛筆、紙"
    ]
  ],
  [
    [
      "block_play",
      "ブロックで見本づくり",
      "見本を選び、ブロックを組み立てる",
      "工程表と残り5分の予告を示す",
      "予告後の切り替えを記録",
      "ブロック、見本"
    ],
    [
      "time_management",
      "タイマーで片付け練習",
      "タイマーとチェック表で片付ける",
      "続きの保管場所を示す",
      "移行時の援助量を記録",
      "タイマー、チェック表"
    ]
  ],
  [
    [
      "origami",
      "折り紙で作品づくり",
      "見本を選び、折り紙を作る",
      "静かな席と見学を選べるようにする",
      "参加方法と疲れを記録",
      "折り紙、見本"
    ],
    [
      "group_art",
      "二人で作品を飾る",
      "希望する役割で作品を飾る",
      "相手との距離と音量を調整する",
      "選んだ役割と交流を記録",
      "台紙、作品"
    ]
  ],
  [
    [
      "minecraft",
      "Minecraftで公園づくり",
      "担当を選び、仲間と公園を建築する",
      "安全なローカル環境で相談を促す",
      "役割選択と相談回数を記録",
      "端末、役割カード"
    ],
    [
      "cooperation",
      "設計図の相談と発表",
      "設計図を見て互いの案を説明する",
      "順番と質問例を示す",
      "相手の案への反応を記録",
      "設計図、紙"
    ]
  ],
  [
    [
      "typing",
      "短文タイピング",
      "短文を入力し、誤りを見直す",
      "速度より正確さを重視する",
      "質問と自己評価を記録",
      "端末、短文教材"
    ],
    [
      "writing",
      "作品紹介文を作る",
      "紹介文を作り、見直して保存する",
      "文章を小分けにし質問を受ける",
      "困った場面の相談を記録",
      "端末、見本"
    ]
  ],
  [
    [
      "shopping",
      "500円の模擬買い物",
      "商品カードから3品以内を選ぶ",
      "リストと予算表を示す",
      "合計と残金の確認を記録",
      "商品カード、模擬硬貨"
    ],
    [
      "money_use",
      "おつりと残金の確認",
      "模擬硬貨で支払いと残金を確認",
      "電卓と確認手順を選べるようにする",
      "計算と相談の方法を記録",
      "模擬硬貨、電卓"
    ]
  ],
  [
    [
      "sst",
      "会話の始め方と終え方",
      "場面カードで会話を練習する",
      "質問例と断る選択を示す",
      "質問と終了の合図を記録",
      "場面カード、例文"
    ],
    [
      "board_games",
      "順番を守るボードゲーム",
      "ルールを確認し、相手と交代する",
      "小集団で待つ合図を示す",
      "相手への確認や質問を記録",
      "ボードゲーム"
    ]
  ],
  [
    [
      "programming",
      "ミニゲームのプログラミング",
      "3工程の表を作り、動作を試す",
      "ローカル教材と終了予告を用意する",
      "工程とエラー対応を記録",
      "端末、工程表"
    ],
    [
      "schedule",
      "制作の進捗と次回計画",
      "進捗を整理し次回の作業を選ぶ",
      "短い振り返りの書式を示す",
      "次回予定の記録を確認",
      "進捗表、タイマー"
    ]
  ],
  [
    [
      "work_preparation",
      "模擬事務の仕分け作業",
      "架空書類を見本どおり仕分ける",
      "確認手順と質問メモを用意する",
      "不明点への相談を記録",
      "架空帳票、チェック表"
    ],
    [
      "self_advocacy",
      "模擬面談で配慮を伝える",
      "自分の強みと希望を説明する",
      "回答方法と休憩を選べるようにする",
      "希望や配慮の伝え方を記録",
      "自己理解シート"
    ]
  ],
  [
    [
      "ball_play",
      "ボール運動を選ぶ",
      "距離や回数を選び、交代で投げる",
      "柔らかいボールと休憩を用意する",
      "選択と疲労の伝達を記録",
      "柔らかいボール"
    ],
    [
      "craft",
      "色を選んで紙工作",
      "色や材料を選んで制作する",
      "二択と見本を用意する",
      "感想と選択方法を記録",
      "紙、色鉛筆"
    ]
  ]
]''')
MARKER = "ryoiku-fictional-day-v1"
DATE = "2026-12-08"

def make_plan(child,sup,activity,index):
    from ai import demo_plan,validate,attach_completion_metadata
    kind,title,action,support,observe,materials=activity
    opts=dict(activity_mode="minecraft" if kind=="minecraft" else "other",kind_code=kind,
              duration=30,theme=title,group_size="個別・小集団（架空）",activity_place="架空の活動室",
              available_materials=materials,edition="ローカル環境（架空）",preferences=child["data"]["participation_notes"])
    sd=sup["data"]
    plan=demo_plan(sd,opts)
    plan.update(title="【デモ】"+title,overview="架空の個別支援計画に基づく動作検証用活動。実際のAI生成・支援実績ではありません。",
        objectives=[sd["short_goal"]],materials=materials.split("、"),
        steps=[dict(minutes=5,phase="導入・選択",child_action="活動内容と役割を選ぶ",staff_support="見本と選択肢を提示する",evaluation="希望を確認"),
               dict(minutes=25,phase="活動・振り返り",child_action=action,staff_support=support,evaluation=observe)],
        accommodations=[sd["accommodation"]],observations=[observe],
        goal_links=[dict(source_goal=sd["short_goal"],program_link=action,check=observe)],
        family_support=sd["family_support"],transition_support=sd["transition_support"],community_support=sd["community_support"],
        note="完全架空・動作検証用。未承認のデモ計画であり実際の支援・外部共有に使用しない。",
        demo_fixture=MARKER,demo_slot=index)
    fields=["domain_health","domain_motor","domain_cognition","domain_language","domain_social"]
    for domain,key in zip(plan["domains"],fields):
        domain.update(reason="架空の個別支援計画との照合用",activity=sd[key],assessment="職員が参加状況と必要な配慮を確認する")
    plan=attach_completion_metadata(validate(plan),child["data"],sd,opts,has_support=True)
    plan.update(activity_place=opts["activity_place"],available_materials=materials)
    return plan

def flow_for(plans):
    from day_flow_multi import parse_multi_input
    a,b=plans
    f={"event_date":DATE,"start_time":"14:00","location":"架空の活動室","audience":"staff",
       "staff_notes":"完全架空・動作検証専用。実施記録ではありません。",
       "before_0_phase":"登所・準備","before_0_minutes":"10","before_0_child_action":"体調と予定を確認する","before_0_staff_support":"希望と休憩を確認する",
       "after_0_phase":"振り返り・帰りの準備","after_0_minutes":"10","after_0_child_action":"感想を伝え、片付ける","after_0_staff_support":"次回の希望を確認する",
       f"between_{a['id']}_phase":"休憩",f"between_{a['id']}_minutes":"10",f"between_{a['id']}_child_action":"水分補給・休憩",f"between_{a['id']}_staff_support":"疲労と希望を確認する"}
    for i,p in enumerate(plans,1):
        f[f"include_{p['id']}"]="yes";f[f"order_{p['id']}"]=str(i)
        f[f"child_plan_{p['id']}_label"]=p["data"]["title"].removeprefix("【デモ】")
    staff=parse_multi_input(plans,f,a["id"])
    child=parse_multi_input(plans,{**f,"audience":"child","child_review":"yes","child_heading":"テスト用活動予定表","child_view":"activities","child_show_name":""},a["id"])
    return {"marker":MARKER,"plan_ids":[a["id"],b["id"]],"staff":staff,"child":child}

def pdf_check(plans,child,sup,snapshot):
    from day_flow import make_flow_pdf
    from child_day_flow import make_child_flow_pdf
    from pypdf import PdfReader
    anchor={**plans[0],"_support":sup,"_day_plans":plans}
    for fn,key in [(make_flow_pdf,"staff"),(make_child_flow_pdf,"child")]:
        data=fn(anchor,child,snapshot[key])
        raw=data.getvalue() if hasattr(data,"getvalue") else data
        assert len(PdfReader(BytesIO(raw)).pages)==1

def seed(fixtures,apply=False,author=None):
    import storage
    with storage.conn() as c:
        c.execute("BEGIN IMMEDIATE" if apply else "BEGIN")
        admins=c.execute("SELECT id,username FROM users WHERE role='admin' AND active=1 ORDER BY id").fetchall()
        chosen=[a for a in admins if author is None or a["username"]==author]
        if len(chosen)!=1:raise SystemExit("有効な管理者を --author で指定してください。")
        uid=chosen[0]["id"]
        count=0; skipped=0
        for i,f in enumerate(fixtures):
            row=c.execute("SELECT * FROM children WHERE code=? AND archived=0",(f["code"],)).fetchone()
            if not row:raise SystemExit(f"{f['code']} が未登録です。先に生徒登録を行ってください。")
            child={**dict(row),"data":storage.dec(row["payload"])}
            if child["data"].get("name")!=f["child"]["name"]:
                raise SystemExit(f"{f['code']} の氏名が一致しません。先にフルネーム版を適用してください。")
            s=c.execute("SELECT * FROM support_plans WHERE child_id=? AND version=1",(row["id"],)).fetchone()
            if not s or storage.dec(s["payload"])!=f["support"]:raise SystemExit(f"{f['code']} の架空計画を確認できません。")
            sup={**dict(s),"data":storage.dec(s["payload"])}
            existing=[]
            for p in c.execute("SELECT * FROM plans WHERE child_id=?",(row["id"],)):
                data=storage.dec(p["content"])
                if data.get("demo_fixture")==MARKER:existing.append({**dict(p),"data":data})
            if existing:
                existing.sort(key=lambda p:p["data"].get("demo_slot",0))
                if len(existing)!=2 or [p["data"].get("demo_slot") for p in existing]!=[1,2] or any(p["provider"]!="demo" or p["model"]!=MARKER for p in existing):
                    raise SystemExit(f"{f['code']} の既存デモ活動が不完全です。全件中止。")
                snapshot=existing[0]["data"].get("demo_day_flow")
                if not snapshot or snapshot.get("marker")!=MARKER or snapshot.get("plan_ids")!=[p["id"] for p in existing]:
                    raise SystemExit(f"{f['code']} の保存済み予定が不完全です。全件中止。")
                skipped+=1
                print(f"{f['code']} 登録済み")
                continue
            plans=[]
            for j,a in enumerate(ACTIVITIES[i],1):
                data=make_plan(child,sup,a,j)
                if apply:
                    pid=c.execute("INSERT INTO plans(child_id,support_id,content,provider,model,author_id,created_at) VALUES(?,?,?,?,?,?,?)",
                                  (row["id"],sup["id"],storage.enc(data),"demo",MARKER,uid,storage.now())).lastrowid
                else:
                    pid=900000+i*2+j
                plans.append(dict(id=pid,child_id=row["id"],support_id=sup["id"],data=data,provider="demo",model=MARKER,status="saved"))
            snapshot=flow_for(plans)
            pdf_check(plans,child,sup,snapshot)
            if apply:
                plans[0]["data"]["demo_day_flow"]=snapshot
                c.execute("UPDATE plans SET content=? WHERE id=?",(storage.enc(plans[0]["data"]),plans[0]["id"]))
            count+=1
            print(f"{f['code']} {child['data']['name']} 14:00–15:30 / 活動2件・完成予定1件")
        print(f"{'登録完了' if apply else '確認のみ'}: 新規活動 {count*2} 件 / 完成予定 {count} 件 / 登録済み {skipped} 人")
    return count,skipped

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply",action="store_true")
    parser.add_argument("--author")
    parser.add_argument("--fixtures",required=True,help="既存の seed-demo-students.py のパス")
    args=parser.parse_args()
    module=runpy.run_path(args.fixtures)
    module["configure_lan"]()
    seed(module["FIXTURES"],args.apply,args.author)
if __name__=="__main__":main()
