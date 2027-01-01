# FieldRise Creator Studio | TikTok 再審査用資料

2027-01-02 JST • Web • 提出保留。下記は開発版に合わせた原稿で、動画や実送信成功の証明ではありません。

## 採用する申請範囲

前回の記録は Scopes mismatch。従来のDirect Post用動画・写真API説明を流用しない。次の表はPortalの目標値であり、現在値を変更した記録ではない。

| 項目 | 候補値・確認方法 |
|---|---|
| App name / platform | FieldRise Creator Studio / Web。アイコン・名称をサイトと統一 |
| Website | https://fieldrise-creator-studio.wryrice16.chatgpt.site/ |
| Terms | https://fieldrise-creator-studio.wryrice16.chatgpt.site/terms |
| Privacy | https://fieldrise-creator-studio.wryrice16.chatgpt.site/privacy |
| Support | https://fieldrise-creator-studio.wryrice16.chatgpt.site/support |
| Login Kit Web redirect | https://fieldrise-creator-studio.wryrice16.chatgpt.site/api/tiktok/callback （末尾スラッシュなし） |
| Login Kit / user.info.basic | 接続先の表示名・アバター。アカウント照合にopen_idを内部利用 |
| Content Posting API / video.upload | 明示操作でMP4をInboxへ。ユーザーがTikTokで編集を続ける |
| 不使用 | Direct Post OFF、video.publishなし。写真API、分析権限、予約公開、音源ID指定なし |

旧GitHub Pages・Supabaseの別アプリ用URLと混ぜない。実際の公開先の変更時は上記全URL、所有権、PULL_FROM_URL、認可リダイレクト、実録のドメインを同時に照合。旧アプリの設定を無断転用しない。

## Portal掲載文案（一般提供と実際の動作確認が前提）

**Short description**

Prepare photos, preview MP4 videos and save captions. Send a video to TikTok to finish editing in the app.

**Products and scopes — English**

FieldRise Creator Studio helps creators prepare their own media and captions on the web. After signing in with ChatGPT, a creator connects TikTok separately via Login Kit. We use user.info.basic to show the destination account’s display name and avatar before transfer. The creator previews one MP4, saves a private draft, confirms the destination and rights, verifies the video, and explicitly requests transfer. The Content Posting API uses video.upload to send the video to TikTok’s Inbox. We show the reported transfer status. The creator opens the Inbox notification, pastes the caption, chooses any eligible sound and decides whether to publish in TikTok. Photos are exported as JPEGs and added manually. We do not request Direct Post or video.publish.

**日本語確認用**

写真はJPEGとして書き出す。動画はプレビュー・下書き保存後、接続先・権利・素材を確認し、本人が明示操作したMP4だけをTikTokに引き継ぐ。通知を開き、コピーした投稿文を貼り付け、利用可能な音源と公開範囲を確認し、公開は本人が判断する。送信結果の不明・通知送信・公開は別の状態。

**再審査コメント案（変更・録画を確認した後だけ使用）**

We removed Direct Post and video.publish from this request. The new recording shows the Login Kit consent flow, the connected account, the MP4 upload action and the resulting TikTok Inbox notification. Photo export does not use the Content Posting API.

## 実録台本・証拠チェック

同一Webドメイン上で初回未承認アプリのSandboxを使う。読める倍率、原則1本、最大5本、各50MB以下。認証情報・一時URL・他の通知を録画に残さない。実際の権限画面と結果は省略しない。テロップは映像で示せたものだけを使用する。

| 目安 | 実操作 | 英語テロップ |
|---|---|---|
| 0:00 | サービス名・アドレス・規約とPrivacyを表示し、Studioへ | Prepare your own content on the web |
| 0:15 | サービス登録後「接続・設定」→「TikTokに接続」。TikTok側の同意項目を表示 | Login Kit · Review permissions |
| 0:40 | 戻った画面で表示名・アバターを確認 | user.info.basic · Verify the destination |
| 0:55 | 制作→動画→権利確認済みMP4を再生→投稿文作成・コピー→下書き保存 | Preview the MP4 and copy the caption |
| 1:20 | 送信先と一時URLの説明→同意→MP4検証。ここでは未送信 | Verify the file before sending |
| 1:40 | 既送信の未確定がなく安全確認が全て済んだ場合のみ、1回だけ明示送信 | video.upload · Send to Inbox, not a public post |
| 2:00 | 実履歴と通知を確認。TikTokで該当通知を開き、同じ動画で編集に進む。公開しない | Finish editing in TikTok |
| 2:25 | 公開範囲と利用可能な音源の選択場所を示して終了 | You decide whether to publish |

## 提出を止める条件

- 未確定の既送信は再送しない。受付IDがない場合はAPI照会できない。ID・処理中だけでは到着証明にならない。通知の送信と実機で開けたことも区別する。
- 旧版の全書込経路停止・処理終了を担保できない間はDB移行・本番反映を行わない。過去の履歴や消費済み許可を維持。現行の指定ユーザー・指定MP4限定の検証機能を一般向け機能として申告しない。
- 一般クリエイターが使える完成サービス、データ削除運用、アクセス制御、利用規約・Privacy整合、実際に動作する公開URLが必要。内部専用・テスト段階のまま提出しない。
- 現行Portalの申請範囲・URL・動画の再照合と、同一版で全権限を示す実録が揃うまで提出しない。過去の断片動画や合成テストは代用不可。

[App Review Guidelines](https://developers.tiktok.com/docs/en/app-review-guidelines) · [Upload a Video as a Draft](https://developers.tiktok.com/docs/en/content-posting-api-reference-upload-video) · [Get Post Status](https://developers.tiktok.com/docs/en/content-posting-api-reference-get-video-status)
