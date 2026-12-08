# 完全架空の動作検証データ（10人）

v2.27 / v2.28 Docker LANテスト環境専用。実在の児童の情報は含みません。AI送信なし。正式版の入力済み個別支援計画を1件ずつ登録します（臨床・福祉実務用の正式計画ではありません）。登録後は通常の利用者一覧で検索できます。

```bash
cd ~
wget -O seed-demo-students.py https://raw.githubusercontent.com/kamo0715/ryoiku-install/main/tools/seed-demo-students.py
sudo docker exec -i ryoiku-lan-test python3 - < seed-demo-students.py
sudo docker exec -i ryoiku-lan-test python3 - --apply < seed-demo-students.py
```

管理者が複数いる場合は `--author 管理者ユーザー名` を指定。初回管理者登録を済ませてください。
登録前にDB・暗号鍵のバックアップを推奨します。旧テスト名と第1版の計画が一致する登録済みデータは、フルネーム＋【テスト】に氏名のみ更新します。ID、他のプロフィール項目、支援計画、活動履歴を維持します。削除済み・識別不能な同一番号があれば全件中止します。正常な再実行時は同じデータをスキップします。
テストデータを取り除く場合は、管理画面で DEMO-001〜010 のみを確認して削除（保管）してください。実在データを登録しないLAN環境でのみ使ってください。
