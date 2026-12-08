#!/usr/bin/env python3
"""LAN Docker test fixture only: 10 fictional children and 10 support plans.
Dry-run by default; --apply writes one SQLite transaction. No network calls.
Use existing encryption and a real active admin ID as author, without creating users.
"""
import argparse
import json
import os
import secrets
import tempfile
from pathlib import Path

FIXTURES = json.loads(r'''[
  {
    "code": "DEMO-001",
    "child": {
      "name": "青野 葵【テスト】",
      "grade": "小学4年",
      "age_band": "小学校高学年",
      "interests": "絵・絵本・カードゲーム",
      "strengths": "絵で出来事を表すことが得意。見本があると取り組みやすい。",
      "needs": "困った時に言葉が出にくく、活動を中断することがある。",
      "sensory_notes": "大きな声が重なる場面では静かな席を選べるようにする。",
      "participation_notes": "気持ちカードと二択を準備し、本人が答える時間を確保する。"
    },
    "support": {
      "period_start": "2026-12-01",
      "period_end": "2027-05-31",
      "child_intentions": "絵やカードで気持ちを伝えたい。",
      "family_intentions": "困った時に無理なく助けを求められるようになってほしい。",
      "assessment": "制作中に困ると手が止まるが、カードを示すと希望を選択できる。",
      "long_goal": "安心できる方法で希望や困りごとを伝え、活動に参加する。",
      "short_goal": "3回の活動のうち2回以上、カード・指さし・言葉のいずれかで困りごとを伝える。",
      "support_policy": "絵カードを活用し、表現方法を本人が選べるようにする。",
      "domain_health": "始まりと終わりに気分と体調をカードで確認する。",
      "domain_motor": "画材を選び、手指の負担に応じて道具を調整する。",
      "domain_cognition": "活動の見本と2段階の手順カードを提示する。",
      "domain_language": "『手伝って』『休みたい』をカードや言葉で伝える機会を作る。",
      "domain_social": "順番のあるカードゲームで、交代の合図を確認する。",
      "accommodation": "回答を急かさず、選択肢の追加も認める。",
      "family_support": "家庭で使いやすい気持ちカードの例を共有する。",
      "transition_support": "次の学年で利用できる伝達方法を本人と整理する。",
      "community_support": "学校等と共有する場合は本人・家族の同意を得て支援方法のみ共有する。",
      "other_notes": "【完全架空・動作検証専用】実在する児童・家族・事業所の記録ではありません。目標値はテスト用の仮設定です。実際の支援・外部共有には使用しないでください。",
      "original_text": "【架空の個別支援計画・テスト用原文】\n本人の希望：絵やカードで気持ちを伝えたい。\n家族の意向：困った時に無理なく助けを求められるようになってほしい。\nアセスメント：制作中に困ると手が止まるが、カードを示すと希望を選択できる。\n長期目標：安心できる方法で希望や困りごとを伝え、活動に参加する。\n短期目標：3回の活動のうち2回以上、カード・指さし・言葉のいずれかで困りごとを伝える。\n支援方針：絵カードを活用し、表現方法を本人が選べるようにする。\n健康・生活：始まりと終わりに気分と体調をカードで確認する。\n運動・感覚：画材を選び、手指の負担に応じて道具を調整する。\n認知・行動：活動の見本と2段階の手順カードを提示する。\n言語・コミュニケーション：『手伝って』『休みたい』をカードや言葉で伝える機会を作る。\n人間関係・社会性：順番のあるカードゲームで、交代の合図を確認する。"
    }
  },
  {
    "code": "DEMO-002",
    "child": {
      "name": "藤川 陽斗【テスト】",
      "grade": "小学5年",
      "age_band": "小学校高学年",
      "interests": "ブロック・パズル・短い運動",
      "strengths": "完成見本のある課題に意欲的で、組み立てが得意。",
      "needs": "好きな活動から次の活動への移行に時間がかかる。",
      "sensory_notes": "座位が続くと姿勢を変えたくなるため、立位や短い運動も選べるようにする。",
      "participation_notes": "残り時間の予告、タイマー、片付けチェックを使用する。"
    },
    "support": {
      "period_start": "2026-12-01",
      "period_end": "2027-05-31",
      "child_intentions": "好きな工作を最後までやりたい。",
      "family_intentions": "次の予定を自分で確認して切り替えられるようになってほしい。",
      "assessment": "終了予告がないと片付けに時間がかかるが、5分前の予告で移行しやすい。",
      "long_goal": "見通しを確認して自分に合う方法で活動を切り替える。",
      "short_goal": "4回中3回、5分前予告の後にチェック表を使って次の活動へ移る。",
      "support_policy": "短時間の課題と休憩を組み合わせ、終了時刻を見える形で示す。",
      "domain_health": "水分補給・休憩・片付けのルーティンを確認する。",
      "domain_motor": "ブロック操作と短時間のストレッチを選択できるようにする。",
      "domain_cognition": "タイマーと手順表を見て残り工程を確認する。",
      "domain_language": "終わらない時は『続きたい』『次回にする』を選んで伝える。",
      "domain_social": "共同制作で順番と片付けの担当を確認する。",
      "accommodation": "完成途中の作品は次回用に保管できるようにする。",
      "family_support": "予告のタイミングや声かけを家庭と共有する。",
      "transition_support": "進級に向けて本人が使いやすい予定確認方法を整理する。",
      "community_support": "連携時は具体的な切り替え支援の工夫のみを共有する。",
      "other_notes": "【完全架空・動作検証専用】実在する児童・家族・事業所の記録ではありません。目標値はテスト用の仮設定です。実際の支援・外部共有には使用しないでください。",
      "original_text": "【架空の個別支援計画・テスト用原文】\n本人の希望：好きな工作を最後までやりたい。\n家族の意向：次の予定を自分で確認して切り替えられるようになってほしい。\nアセスメント：終了予告がないと片付けに時間がかかるが、5分前の予告で移行しやすい。\n長期目標：見通しを確認して自分に合う方法で活動を切り替える。\n短期目標：4回中3回、5分前予告の後にチェック表を使って次の活動へ移る。\n支援方針：短時間の課題と休憩を組み合わせ、終了時刻を見える形で示す。\n健康・生活：水分補給・休憩・片付けのルーティンを確認する。\n運動・感覚：ブロック操作と短時間のストレッチを選択できるようにする。\n認知・行動：タイマーと手順表を見て残り工程を確認する。\n言語・コミュニケーション：終わらない時は『続きたい』『次回にする』を選んで伝える。\n人間関係・社会性：共同制作で順番と片付けの担当を確認する。"
    }
  },
  {
    "code": "DEMO-003",
    "child": {
      "name": "森谷 陽葵【テスト】",
      "grade": "小学6年",
      "age_band": "小学校高学年",
      "interests": "折り紙・読書・静かな工作",
      "strengths": "細かい作業を丁寧に進め、見本をよく観察する。",
      "needs": "大人数の場面では発言を控え、参加を迷うことがある。",
      "sensory_notes": "複数の音が重なる時は静かな席や休憩を選択できるようにする。",
      "participation_notes": "見学からの参加や二人組など、段階的に参加方法を選ぶ。"
    },
    "support": {
      "period_start": "2026-12-01",
      "period_end": "2027-05-31",
      "child_intentions": "静かな場所で工作をして、できた作品を見せたい。",
      "family_intentions": "安心できる方法で同年代と関われるようになってほしい。",
      "assessment": "少人数では作業の説明を聞き取り、作品を見せることができる。",
      "long_goal": "自分で参加方法を選び、安心して少人数活動に関わる。",
      "short_goal": "週1回、見学・個別・二人組の中から参加方法を選び、希望を伝える。",
      "support_policy": "無理な集団参加を求めず、本人の選択に合わせて人数を調整する。",
      "domain_health": "活動前後に疲れ具合を確認し休憩場所を提示する。",
      "domain_motor": "折り紙やはさみを使い、手指の疲れに応じて休む。",
      "domain_cognition": "手順を写真や見本で示し、自分のペースで進める。",
      "domain_language": "『見るだけ』『一緒にやる』などの意思表示を練習する。",
      "domain_social": "二人組の制作で材料を渡す・作品を見せる機会を作る。",
      "accommodation": "音量と座席位置を調整し、退出や再参加を認める。",
      "family_support": "家庭で落ち着ける環境について情報交換する。",
      "transition_support": "中学進学時の環境変化に備え、安心できる条件を整理する。",
      "community_support": "関係機関と共有する前に本人・家族へ確認する。",
      "other_notes": "【完全架空・動作検証専用】実在する児童・家族・事業所の記録ではありません。目標値はテスト用の仮設定です。実際の支援・外部共有には使用しないでください。",
      "original_text": "【架空の個別支援計画・テスト用原文】\n本人の希望：静かな場所で工作をして、できた作品を見せたい。\n家族の意向：安心できる方法で同年代と関われるようになってほしい。\nアセスメント：少人数では作業の説明を聞き取り、作品を見せることができる。\n長期目標：自分で参加方法を選び、安心して少人数活動に関わる。\n短期目標：週1回、見学・個別・二人組の中から参加方法を選び、希望を伝える。\n支援方針：無理な集団参加を求めず、本人の選択に合わせて人数を調整する。\n健康・生活：活動前後に疲れ具合を確認し休憩場所を提示する。\n運動・感覚：折り紙やはさみを使い、手指の疲れに応じて休む。\n認知・行動：手順を写真や見本で示し、自分のペースで進める。\n言語・コミュニケーション：『見るだけ』『一緒にやる』などの意思表示を練習する。\n人間関係・社会性：二人組の制作で材料を渡す・作品を見せる機会を作る。"
    }
  },
  {
    "code": "DEMO-004",
    "child": {
      "name": "高瀬 蒼太【テスト】",
      "grade": "中学1年",
      "age_band": "中学生",
      "interests": "Minecraft・建築・地図",
      "strengths": "立体的な配置や建築のアイデアを考えることが得意。",
      "needs": "共同制作で自分の案を優先し、役割分担の調整に時間を要する。",
      "sensory_notes": "画面を長時間見続けないよう休憩を選択できる環境を作る。",
      "participation_notes": "ローカルの安全なワールド、役割カード、相談タイムを用意する。"
    },
    "support": {
      "period_start": "2026-12-01",
      "period_end": "2027-05-31",
      "child_intentions": "友達と大きな公園を作りたい。",
      "family_intentions": "相手の意見を聞きながら協力できるようになってほしい。",
      "assessment": "個別建築は自立して進める。共同建築では設計案が異なると作業が止まることがある。",
      "long_goal": "共同制作で意見の違いを調整し、役割を分担して完成を目指す。",
      "short_goal": "3回中2回、開始前に役割を1つ選び、制作中に1回以上仲間と相談する。",
      "support_policy": "Minecraftの共同建築を用い、計画・相談・制作・振り返りを短い単位で行う。",
      "domain_health": "画面休憩と終了時間を事前に確認する。",
      "domain_motor": "マウス・キーボードの操作環境と姿勢を調整する。",
      "domain_cognition": "設計図と工程表を用いて作業順序を決める。",
      "domain_language": "提案と質問の例文を使って意見を伝える。",
      "domain_social": "役割交代と相手の案を取り入れる機会を作る。",
      "accommodation": "対戦や公開サーバーへの接続は不要。本人の同意を得て役割を決める。",
      "family_support": "家庭とゲーム時間や協働時の声かけを共有する。",
      "transition_support": "学校のグループ課題にも応用できる相談方法を整理する。",
      "community_support": "外部共有は建築物ではなく支援目標と方法に限定する。",
      "other_notes": "【完全架空・動作検証専用】実在する児童・家族・事業所の記録ではありません。目標値はテスト用の仮設定です。実際の支援・外部共有には使用しないでください。",
      "original_text": "【架空の個別支援計画・テスト用原文】\n本人の希望：友達と大きな公園を作りたい。\n家族の意向：相手の意見を聞きながら協力できるようになってほしい。\nアセスメント：個別建築は自立して進める。共同建築では設計案が異なると作業が止まることがある。\n長期目標：共同制作で意見の違いを調整し、役割を分担して完成を目指す。\n短期目標：3回中2回、開始前に役割を1つ選び、制作中に1回以上仲間と相談する。\n支援方針：Minecraftの共同建築を用い、計画・相談・制作・振り返りを短い単位で行う。\n健康・生活：画面休憩と終了時間を事前に確認する。\n運動・感覚：マウス・キーボードの操作環境と姿勢を調整する。\n認知・行動：設計図と工程表を用いて作業順序を決める。\n言語・コミュニケーション：提案と質問の例文を使って意見を伝える。\n人間関係・社会性：役割交代と相手の案を取り入れる機会を作る。"
    }
  },
  {
    "code": "DEMO-005",
    "child": {
      "name": "西原 結衣【テスト】",
      "grade": "中学2年",
      "age_band": "中学生",
      "interests": "タイピング・イラスト・文章作成",
      "strengths": "短い文章を考えることやデジタルイラストが得意。",
      "needs": "入力の誤りが続くと焦り、質問せずに作業を止めることがある。",
      "sensory_notes": "キー入力時に手が疲れる場合は休憩や姿勢の調整を行う。",
      "participation_notes": "正確さを優先し、短い練習と質問カードを用意する。"
    },
    "support": {
      "period_start": "2026-12-01",
      "period_end": "2027-05-31",
      "child_intentions": "パソコンで自分の作品紹介文を書きたい。",
      "family_intentions": "失敗を気にしすぎず必要な時に質問できるようになってほしい。",
      "assessment": "短文の入力には集中できるが、修正箇所が分からないと作業が止まりやすい。",
      "long_goal": "デジタルツールで考えを表現し、困った時に援助を求められる。",
      "short_goal": "10分の入力練習後に自己評価を行い、必要時に質問を1回以上する。",
      "support_policy": "入力速度の競争は行わず、目標を本人と決めて達成過程を確認する。",
      "domain_health": "画面と手指の疲労を確認し、5分程度の休憩を選べるようにする。",
      "domain_motor": "キーボード・椅子の位置を調整し、負担の少ない操作を試す。",
      "domain_cognition": "文章を短いまとまりに分け、入力・見直し・保存の順に進める。",
      "domain_language": "質問の例文を手元に置き、言葉またはカードで援助を求める。",
      "domain_social": "作品紹介の読み上げや相互感想を本人の希望に応じて行う。",
      "accommodation": "速度ランキングを強制せず、音声入力も選択肢とする。",
      "family_support": "家庭では本人の作品や達成感を中心に共有する。",
      "transition_support": "授業や進路で使える文書作成と質問方法を整理する。",
      "community_support": "共有時に作品中の個人識別情報を除く。",
      "other_notes": "【完全架空・動作検証専用】実在する児童・家族・事業所の記録ではありません。目標値はテスト用の仮設定です。実際の支援・外部共有には使用しないでください。",
      "original_text": "【架空の個別支援計画・テスト用原文】\n本人の希望：パソコンで自分の作品紹介文を書きたい。\n家族の意向：失敗を気にしすぎず必要な時に質問できるようになってほしい。\nアセスメント：短文の入力には集中できるが、修正箇所が分からないと作業が止まりやすい。\n長期目標：デジタルツールで考えを表現し、困った時に援助を求められる。\n短期目標：10分の入力練習後に自己評価を行い、必要時に質問を1回以上する。\n支援方針：入力速度の競争は行わず、目標を本人と決めて達成過程を確認する。\n健康・生活：画面と手指の疲労を確認し、5分程度の休憩を選べるようにする。\n運動・感覚：キーボード・椅子の位置を調整し、負担の少ない操作を試す。\n認知・行動：文章を短いまとまりに分け、入力・見直し・保存の順に進める。\n言語・コミュニケーション：質問の例文を手元に置き、言葉またはカードで援助を求める。\n人間関係・社会性：作品紹介の読み上げや相互感想を本人の希望に応じて行う。"
    }
  },
  {
    "code": "DEMO-006",
    "child": {
      "name": "川瀬 陸【テスト】",
      "grade": "中学3年",
      "age_band": "中学生",
      "interests": "買い物・料理・交通機関",
      "strengths": "数字や商品価格の比較に興味がある。",
      "needs": "複数の手順がある買い物では予算の確認を忘れることがある。",
      "sensory_notes": "混雑や強いにおいが苦手な時は室内の模擬活動を選べるようにする。",
      "participation_notes": "架空の商品カード、模擬硬貨、買い物リストを用意する。"
    },
    "support": {
      "period_start": "2026-12-01",
      "period_end": "2027-05-31",
      "child_intentions": "自分でおやつの買い物をしたい。",
      "family_intentions": "予算の範囲で選び、必要な時に相談できるようになってほしい。",
      "assessment": "価格の比較は得意だが、合計額と残金の確認に支援が必要。",
      "long_goal": "必要な物を選び、予算と手順を確認しながら生活活動に取り組む。",
      "short_goal": "500円の模擬予算で3品以内を選び、合計と残金を4回中3回確認する。",
      "support_policy": "買い物の模擬活動を通して計算・選択・相談を練習する。",
      "domain_health": "食材や衛生に関する注意点を活動前に確認する。",
      "domain_motor": "模擬硬貨や商品カードを扱い、疲れに応じて電卓を使用する。",
      "domain_cognition": "買い物リスト・予算・合計・残金の順に確認する。",
      "domain_language": "店員役へ質問し、困った時に相談する練習を行う。",
      "domain_social": "買う人・店員役の交代を行い、相手を待つ練習をする。",
      "accommodation": "実際の金銭や決済は用いず、失敗時は一緒に確認する。",
      "family_support": "家庭でできる買い物準備を本人・家族と相談する。",
      "transition_support": "高校進学に向け、生活に必要な予算確認方法を整理する。",
      "community_support": "外出活動を行う場合の安全確認は事業所の手順に従う。",
      "other_notes": "【完全架空・動作検証専用】実在する児童・家族・事業所の記録ではありません。目標値はテスト用の仮設定です。実際の支援・外部共有には使用しないでください。",
      "original_text": "【架空の個別支援計画・テスト用原文】\n本人の希望：自分でおやつの買い物をしたい。\n家族の意向：予算の範囲で選び、必要な時に相談できるようになってほしい。\nアセスメント：価格の比較は得意だが、合計額と残金の確認に支援が必要。\n長期目標：必要な物を選び、予算と手順を確認しながら生活活動に取り組む。\n短期目標：500円の模擬予算で3品以内を選び、合計と残金を4回中3回確認する。\n支援方針：買い物の模擬活動を通して計算・選択・相談を練習する。\n健康・生活：食材や衛生に関する注意点を活動前に確認する。\n運動・感覚：模擬硬貨や商品カードを扱い、疲れに応じて電卓を使用する。\n認知・行動：買い物リスト・予算・合計・残金の順に確認する。\n言語・コミュニケーション：店員役へ質問し、困った時に相談する練習を行う。\n人間関係・社会性：買う人・店員役の交代を行い、相手を待つ練習をする。"
    }
  },
  {
    "code": "DEMO-007",
    "child": {
      "name": "桜井 芽依【テスト】",
      "grade": "高校1年",
      "age_band": "高校生",
      "interests": "音楽・ボードゲーム・会話",
      "strengths": "好きな話題を詳しく説明し、ルールを理解するのが得意。",
      "needs": "相手の話を待つことや、会話の終了を判断するのが難しい場面がある。",
      "sensory_notes": "にぎやかな場所では落ち着いた小集団を選べるようにする。",
      "participation_notes": "会話の順番カードとロールプレイ、振り返りシートを用意する。"
    },
    "support": {
      "period_start": "2026-12-01",
      "period_end": "2027-05-31",
      "child_intentions": "趣味の話を友達と楽しくしたい。",
      "family_intentions": "相手と気持ちよくやり取りできるようになってほしい。",
      "assessment": "興味のある話題では会話が続く。順番の見本を示すと相手にも質問できる。",
      "long_goal": "相互に話を聞き、本人に合った方法で会話を続けたり終えたりする。",
      "short_goal": "小集団のSSTで相手への質問または確認を1回以上行い、終了の合図を選ぶ。",
      "support_policy": "正解を押し付けず、本人が使いやすい会話の選択肢を練習する。",
      "domain_health": "会話前後に疲労を確認し、参加・休憩を選択できるようにする。",
      "domain_motor": "音量や着席位置を調整し、身体的な負担を軽減する。",
      "domain_cognition": "会話の場面カードを使い、開始・継続・終了を整理する。",
      "domain_language": "質問、共感、断り方の例を本人と考える。",
      "domain_social": "ボードゲームで順番と相手の意見を尊重する経験を作る。",
      "accommodation": "視線合わせや発言を強制せず、参加方法の選択を認める。",
      "family_support": "家庭で効果的だった声かけを情報交換する。",
      "transition_support": "学校・将来の職場での相談方法を本人と整理する。",
      "community_support": "本人が希望する支援方法を同意の範囲で関係機関と共有する。",
      "other_notes": "【完全架空・動作検証専用】実在する児童・家族・事業所の記録ではありません。目標値はテスト用の仮設定です。実際の支援・外部共有には使用しないでください。",
      "original_text": "【架空の個別支援計画・テスト用原文】\n本人の希望：趣味の話を友達と楽しくしたい。\n家族の意向：相手と気持ちよくやり取りできるようになってほしい。\nアセスメント：興味のある話題では会話が続く。順番の見本を示すと相手にも質問できる。\n長期目標：相互に話を聞き、本人に合った方法で会話を続けたり終えたりする。\n短期目標：小集団のSSTで相手への質問または確認を1回以上行い、終了の合図を選ぶ。\n支援方針：正解を押し付けず、本人が使いやすい会話の選択肢を練習する。\n健康・生活：会話前後に疲労を確認し、参加・休憩を選択できるようにする。\n運動・感覚：音量や着席位置を調整し、身体的な負担を軽減する。\n認知・行動：会話の場面カードを使い、開始・継続・終了を整理する。\n言語・コミュニケーション：質問、共感、断り方の例を本人と考える。\n人間関係・社会性：ボードゲームで順番と相手の意見を尊重する経験を作る。"
    }
  },
  {
    "code": "DEMO-008",
    "child": {
      "name": "水野 蓮【テスト】",
      "grade": "高校2年",
      "age_band": "高校生",
      "interests": "プログラミング・ロボット・電子工作",
      "strengths": "論理的に試行錯誤し、エラーを調べることが得意。",
      "needs": "興味がある作業に集中すると時間配分や終了予定を忘れる。",
      "sensory_notes": "画面と機器の長時間使用に配慮し、休憩の選択肢を設ける。",
      "participation_notes": "小さな課題、工程チェックリスト、ローカル実行環境を準備する。"
    },
    "support": {
      "period_start": "2026-12-01",
      "period_end": "2027-05-31",
      "child_intentions": "自分で簡単なゲームを作って発表したい。",
      "family_intentions": "計画を立て、休憩や期限も意識して取り組めるようになってほしい。",
      "assessment": "課題に自発的に取り組む。終了時刻を見える形で提示すると見直しへ移りやすい。",
      "long_goal": "計画・実行・振り返りを自分に合う手段で管理する。",
      "short_goal": "30分の制作で3工程のチェックリストを作り、終了前に進捗と次回予定を記録する。",
      "support_policy": "安全なローカル教材を使用し、本人が工程と終了条件を決める。",
      "domain_health": "作業前に終了時刻と目・手の休憩を確認する。",
      "domain_motor": "机・画面位置を調整し、操作の疲労に配慮する。",
      "domain_cognition": "課題を分割し、エラーを仮説・確認・修正の順に記録する。",
      "domain_language": "進捗や困りごとを短い説明文にまとめる。",
      "domain_social": "ペア活動では役割を相談し、互いの成果を確認する。",
      "accommodation": "公開や外部送信を必須にせず、架空の素材を使用する。",
      "family_support": "家庭と制作時間・終了時の確認方法を共有する。",
      "transition_support": "進路に応じて工程管理と質問方法を整理する。",
      "community_support": "実習先と共有する情報は本人・家族の同意で限定する。",
      "other_notes": "【完全架空・動作検証専用】実在する児童・家族・事業所の記録ではありません。目標値はテスト用の仮設定です。実際の支援・外部共有には使用しないでください。",
      "original_text": "【架空の個別支援計画・テスト用原文】\n本人の希望：自分で簡単なゲームを作って発表したい。\n家族の意向：計画を立て、休憩や期限も意識して取り組めるようになってほしい。\nアセスメント：課題に自発的に取り組む。終了時刻を見える形で提示すると見直しへ移りやすい。\n長期目標：計画・実行・振り返りを自分に合う手段で管理する。\n短期目標：30分の制作で3工程のチェックリストを作り、終了前に進捗と次回予定を記録する。\n支援方針：安全なローカル教材を使用し、本人が工程と終了条件を決める。\n健康・生活：作業前に終了時刻と目・手の休憩を確認する。\n運動・感覚：机・画面位置を調整し、操作の疲労に配慮する。\n認知・行動：課題を分割し、エラーを仮説・確認・修正の順に記録する。\n言語・コミュニケーション：進捗や困りごとを短い説明文にまとめる。\n人間関係・社会性：ペア活動では役割を相談し、互いの成果を確認する。"
    }
  },
  {
    "code": "DEMO-009",
    "child": {
      "name": "小森 咲良【テスト】",
      "grade": "高校3年",
      "age_band": "高校生",
      "interests": "事務作業・文書整理・手帳",
      "strengths": "チェックリストを使った整理や丁寧な確認が得意。",
      "needs": "初めての作業では判断に迷い、質問を控える場面がある。",
      "sensory_notes": "長時間の作業では疲労に応じて休憩を取れるようにする。",
      "participation_notes": "模擬事務作業、相談メモ、手順書を使い就労準備を行う。"
    },
    "support": {
      "period_start": "2026-12-01",
      "period_end": "2027-05-31",
      "child_intentions": "卒業後に役立つ仕事の練習をしたい。",
      "family_intentions": "自分の得意・苦手を理解し、必要な配慮を伝えられるようになってほしい。",
      "assessment": "見本のある仕分け作業は安定する。不明点があると確認をためらうことがある。",
      "long_goal": "自分の強みと必要な配慮を理解し、作業の確認や相談を行う。",
      "short_goal": "模擬事務作業で手順を確認し、不明点があれば質問メモを使用する。",
      "support_policy": "就労を想定した安全な模擬課題で自己理解と相談スキルを支援する。",
      "domain_health": "体調確認と休憩の希望を伝える方法を確認する。",
      "domain_motor": "筆記・PC作業の姿勢を調整し、疲れに応じて作業を変更する。",
      "domain_cognition": "手順書と終了チェックを用いて仕分け・照合を行う。",
      "domain_language": "報告・連絡・相談の例文を本人と作成する。",
      "domain_social": "職員との模擬面談や役割分担を通して希望を伝える。",
      "accommodation": "実在の会社や個人情報を教材に使用せず、架空の帳票を使う。",
      "family_support": "卒業後の生活に向け本人・家族の希望を確認する。",
      "transition_support": "本人の希望に沿って支援機関や進路先への引き継ぎを準備する。",
      "community_support": "同意の範囲で本人の強み・配慮を関係機関と共有する。",
      "other_notes": "【完全架空・動作検証専用】実在する児童・家族・事業所の記録ではありません。目標値はテスト用の仮設定です。実際の支援・外部共有には使用しないでください。",
      "original_text": "【架空の個別支援計画・テスト用原文】\n本人の希望：卒業後に役立つ仕事の練習をしたい。\n家族の意向：自分の得意・苦手を理解し、必要な配慮を伝えられるようになってほしい。\nアセスメント：見本のある仕分け作業は安定する。不明点があると確認をためらうことがある。\n長期目標：自分の強みと必要な配慮を理解し、作業の確認や相談を行う。\n短期目標：模擬事務作業で手順を確認し、不明点があれば質問メモを使用する。\n支援方針：就労を想定した安全な模擬課題で自己理解と相談スキルを支援する。\n健康・生活：体調確認と休憩の希望を伝える方法を確認する。\n運動・感覚：筆記・PC作業の姿勢を調整し、疲れに応じて作業を変更する。\n認知・行動：手順書と終了チェックを用いて仕分け・照合を行う。\n言語・コミュニケーション：報告・連絡・相談の例文を本人と作成する。\n人間関係・社会性：職員との模擬面談や役割分担を通して希望を伝える。"
    }
  },
  {
    "code": "DEMO-010",
    "child": {
      "name": "朝倉 湊【テスト】",
      "grade": "小学6年",
      "age_band": "小学校高学年",
      "interests": "ボール運動・紙工作・色塗り",
      "strengths": "身体を使う遊びや色を組み合わせる制作を楽しめる。",
      "needs": "初めての活動で選択肢が多いと決めるまでに時間がかかる。",
      "sensory_notes": "動きの強さや疲労に合わせて休憩と座位活動を選べるようにする。",
      "participation_notes": "二択カード、柔らかいボール、制作見本を用意する。"
    },
    "support": {
      "period_start": "2026-12-01",
      "period_end": "2027-05-31",
      "child_intentions": "運動も工作も自分で選びたい。",
      "family_intentions": "本人の希望で活動を決め、無理なく最後まで参加してほしい。",
      "assessment": "二択で提示すると希望を示しやすい。運動後の制作にも取り組める。",
      "long_goal": "活動を自分で選び、体調に応じて参加方法を調整する。",
      "short_goal": "4回中3回、開始時に活動を2択から選び、終了時に感想を伝える。",
      "support_policy": "短い運動と制作を組み合わせ、選択・実施・振り返りを繰り返す。",
      "domain_health": "準備運動と水分補給、疲労確認を行う。",
      "domain_motor": "柔らかいボールを使い、距離や回数を本人と調整する。",
      "domain_cognition": "二択カードで予定を決め、順番を見える形で提示する。",
      "domain_language": "好き・難しい・もう一度などを言葉やカードで表す。",
      "domain_social": "交代でボールを渡す活動や共同制作を行う。",
      "accommodation": "参加を強制せず、座位での制作や見学も選択肢とする。",
      "family_support": "本人が選びやすい提示方法を家庭と共有する。",
      "transition_support": "中学進学に向け、自分で休憩を選ぶ方法を整理する。",
      "community_support": "必要時は本人・家族の同意のもと参加環境の工夫を共有する。",
      "other_notes": "【完全架空・動作検証専用】実在する児童・家族・事業所の記録ではありません。目標値はテスト用の仮設定です。実際の支援・外部共有には使用しないでください。",
      "original_text": "【架空の個別支援計画・テスト用原文】\n本人の希望：運動も工作も自分で選びたい。\n家族の意向：本人の希望で活動を決め、無理なく最後まで参加してほしい。\nアセスメント：二択で提示すると希望を示しやすい。運動後の制作にも取り組める。\n長期目標：活動を自分で選び、体調に応じて参加方法を調整する。\n短期目標：4回中3回、開始時に活動を2択から選び、終了時に感想を伝える。\n支援方針：短い運動と制作を組み合わせ、選択・実施・振り返りを繰り返す。\n健康・生活：準備運動と水分補給、疲労確認を行う。\n運動・感覚：柔らかいボールを使い、距離や回数を本人と調整する。\n認知・行動：二択カードで予定を決め、順番を見える形で提示する。\n言語・コミュニケーション：好き・難しい・もう一度などを言葉やカードで表す。\n人間関係・社会性：交代でボールを渡す活動や共同制作を行う。"
    }
  }
]''')

LEGACY_NAMES = {
    "DEMO-001": "【テスト】あおい",
    "DEMO-002": "【テスト】はると",
    "DEMO-003": "【テスト】ひまり",
    "DEMO-004": "【テスト】そうた",
    "DEMO-005": "【テスト】ゆい",
    "DEMO-006": "【テスト】りく",
    "DEMO-007": "【テスト】めい",
    "DEMO-008": "【テスト】れん",
    "DEMO-009": "【テスト】さくら",
    "DEMO-010": "【テスト】みなと"
}

def validate():
    from app import CHILD_FIELDS, SUPPORT_FIELDS
    assert len(FIXTURES) == 10
    assert len({f["code"] for f in FIXTURES}) == 10
    for f in FIXTURES:
        assert set(f["child"]) == set(CHILD_FIELDS)
        assert set(f["support"]) == set(SUPPORT_FIELDS)
        assert all(isinstance(v, str) and v.strip() for v in f["child"].values())
        assert all(isinstance(v, str) and v.strip() for v in f["support"].values())
        assert f["child"]["name"].endswith("【テスト】")
        assert f["code"].startswith("DEMO-")

def configure_lan():
    root = Path("/data")
    db, env = root / "ryoiku.sqlite3", root / "secrets.env"
    if not os.environ.get("LAN_BIND_IP") or not os.environ.get("LAN_ALLOWED_CIDR"):
        raise SystemExit("LAN Dockerテスト環境以外では実行できません。")
    if not db.is_file() or not env.is_file() or db.is_symlink() or env.is_symlink():
        raise SystemExit("既存DB・暗号鍵が見つかりません。初回管理者登録を先に行ってください。")
    if env.stat().st_mode & 0o077:
        raise SystemExit("暗号鍵ファイルの権限を確認してください。")
    vals = dict(line.split("=",1) for line in env.read_text(encoding="utf-8").splitlines()
                if "=" in line and not line.startswith("#"))
    for key in ("APP_SECRET","DATA_ENCRYPTION_KEY"):
        if not vals.get(key):
            raise SystemExit("暗号鍵設定が不完全です。")
        os.environ[key] = vals[key]
    os.environ["APP_DB_PATH"] = str(db)
    os.environ["APP_LOG_DIR"] = str(root / "logs")
    os.environ["APP_COOKIE_SECURE"] = "false"

def seed(apply=False, author=None):
    import storage
    validate()
    with storage.conn() as c:
        c.execute("BEGIN IMMEDIATE" if apply else "BEGIN")
        admins = c.execute("SELECT id,username FROM users WHERE role='admin' AND active=1 ORDER BY id").fetchall()
        if author is None:
            if len(admins) != 1:
                raise SystemExit("有効な管理者が1人ではありません。--author 管理者ユーザー名 を指定してください。")
            uid = admins[0]["id"]
        else:
            matches = [r for r in admins if r["username"] == author]
            if len(matches) != 1:
                raise SystemExit("指定された有効な管理者が見つかりません。")
            uid = matches[0]["id"]
        # Confirm that the current key can decrypt existing records before writing.
        sample = c.execute("SELECT payload FROM children LIMIT 1").fetchone()
        if sample:
            storage.dec(sample["payload"])
        pending, skipped, renamed = [], [], []
        for f in FIXTURES:
            row = c.execute("SELECT id,payload,archived FROM children WHERE code=?", (f["code"],)).fetchone()
            if row is None:
                pending.append(f)
                continue
            # Only recognize the exact original fixture name and matching first plan.
            # Preserve all other child fields, subsequent plan versions and activity history.
            existing = storage.dec(row["payload"])
            first = c.execute("SELECT payload FROM support_plans WHERE child_id=? AND version=1", (row["id"],)).fetchone()
            name = existing.get("name")
            if row["archived"] or not first or storage.dec(first["payload"]) != f["support"] or name not in (LEGACY_NAMES[f["code"]], f["child"]["name"]):
                raise SystemExit(f"{f['code']} は未確認・削除済みデータと重複します。安全のため全件中止しました。")
            if name == LEGACY_NAMES[f["code"]]:
                existing["name"] = f["child"]["name"]
                renamed.append((f["code"],row["id"],existing))
            else:
                skipped.append(f["code"])
        if apply:
            stamp = storage.now()
            for code,cid,payload in renamed:
                c.execute("UPDATE children SET payload=?,updated_at=? WHERE id=?", (storage.enc(payload),stamp,cid))
            for f in pending:
                cid = c.execute("INSERT INTO children(code,payload,created_by,created_at,updated_at) VALUES(?,?,?,?,?)",
                    (f["code"],storage.enc(f["child"]),uid,stamp,stamp)).lastrowid
                c.execute("INSERT INTO support_plans(child_id,version,payload,author_id,created_at) VALUES(?,?,?,?,?)",
                    (cid,1,storage.enc(f["support"]),uid,stamp))
        print(("登録完了" if apply else "プレビュー（DB変更なし）") + f": 新規 {len(pending)} 人・計画 {len(pending)} 件 / 氏名更新 {len(renamed)} 人 / 登録済み {len(skipped)} 人")
        rename_codes = {r[0] for r in renamed}
        for f in FIXTURES:
            state = "登録済み" if f["code"] in skipped else ("氏名更新" if f["code"] in rename_codes else "新規登録")
            print(f"{f['code']}  {f['child']['name']}  {f['child']['grade']}  {state}")
    return len(pending), len(skipped), len(renamed)

def self_test():
    from cryptography.fernet import Fernet
    with tempfile.TemporaryDirectory(prefix="ryoiku-demo-fixture-") as d:
        os.environ.update(APP_SECRET=secrets.token_urlsafe(48), DATA_ENCRYPTION_KEY=Fernet.generate_key().decode(),
            APP_DB_PATH=str(Path(d)/"test.sqlite3"), APP_LOG_DIR=str(Path(d)/"logs"), APP_COOKIE_SECURE="false")
        import storage
        storage.init_db()
        storage.create_user("fixture-admin",secrets.token_urlsafe(32),"admin")
        assert seed(False) == (10,0,0)
        assert len(storage.all_children()) == 0
        assert seed(True) == (10,0,0)
        assert seed(True) == (0,10,0)
        children = storage.all_children()
        assert len(children) == 10
        # Reproduce original registration and a subsequent staff edit.
        old_ids = {ch["code"]:ch["id"] for ch in children}
        with storage.conn() as c:
            for ch in children:
                payload = dict(ch["data"])
                payload["name"] = LEGACY_NAMES[ch["code"]]
                if ch["code"] == "DEMO-001":
                    payload["interests"] = "追記した架空の興味"
                c.execute("UPDATE children SET payload=? WHERE id=?", (storage.enc(payload),ch["id"]))
        assert seed(False) == (0,0,10)
        assert seed(True) == (0,0,10)
        assert seed(True) == (0,10,0)
        children = storage.all_children()
        assert {ch["code"]:ch["id"] for ch in children} == old_ids
        assert next(ch for ch in children if ch["code"]=="DEMO-001")["data"]["interests"] == "追記した架空の興味"
        assert all(ch["data"]["name"].endswith("【テスト】") for ch in children)
        for child in children:
            plan = storage.latest_support(child["id"])
            assert plan and plan["version"] == 1 and plan["data"]["domain_social"]
        with storage.conn() as c:
            assert c.execute("SELECT COUNT(*) FROM support_plans").fetchone()[0] == 10
            assert "【テスト】" not in c.execute("SELECT payload FROM children LIMIT 1").fetchone()[0]
            c.execute("UPDATE children SET archived=1 WHERE code='DEMO-010'")
        try:
            seed(True)
        except SystemExit:
            pass
        else:
            raise AssertionError("Archived collision not rejected")
        with storage.conn() as c:
            assert c.execute("SELECT COUNT(*) FROM children").fetchone()[0] == 10
            assert c.execute("SELECT COUNT(*) FROM support_plans").fetchone()[0] == 10
        print("PASS: actual storage schema, encryption, dry-run, 10 plans, idempotency, collision safety")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="10人分を実際に登録する")
    mode.add_argument("--self-test", action="store_true", help="一時DBのみを使う検証")
    parser.add_argument("--author", help="有効な既存管理者のユーザー名（複数いる場合に必須）")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    configure_lan()
    seed(args.apply,args.author)

if __name__ == "__main__":
    main()
