# Suno AI 共通参照
彩花・桃花・Museは作業開始時にこのページと [ダウンロード運用](download_policy.md) を読み、対象の承認済みコミットを記録する。FIELD TESTは [専用入口](../field_test/README.md) と系列別JSONを参照し、MARKETへの転用は別途審査する。以前の資料は保存し、仕様更新時は確認日と根拠を追記する。

## 操作早見表（2026-12-06 JST）
「提供画面」は社内原本を確認した項目。「公式」はリンク先の記載。「未確認」は画面操作・適用範囲の追加照合を要する項目。

| 機能 | 手順と目的 | 制限・確認根拠 |
|---|---|---|
| 楽曲詳細 | Libraryから曲を開き、曲名・作成日・再生尺・Lyrics・Stylesを見る。StylesのMoreで詳細へ。 | 提供画面。編集者表示と閲覧者表示の差は未確認。 |
| 楽曲メニュー／Remix | 詳細の「…」からRemixサブメニューを開いて派生操作を選ぶ。 | 提供画面で入口を確認。個別の権限・クレジットは実行前に確認。 |
| Edit／Song Editor | 「…」のEditから編集操作へ。Song Editorで波形範囲を選択し、必要に応じて置換・削除を選ぶ。 | 入口と編集画面は提供画面。詳細は [公式](https://help.suno.com/en/articles/6141505)。 |
| Styles／Exclude Styles | CustomのStylesに曲調、Advanced OptionsのExcludeに避ける要素を入力。編集画面の表示も確認。 | 指示の実現は生成後に検証。提供画面と [公式](https://help.suno.com/en/articles/3161921)。 |
| Manual BPM／Follow Track | StudioのTransport → Project Tempoから固定テンポまたは素材に追随する設定を選ぶ。 | [公式](https://help.suno.com/en/articles/8121281)。プロジェクト設定と初回生成プロンプトを別々に記録。 |
| Get Stems | Workspace／LibraryのMore ActionsからGet Stems。Song Editorにも入口がある。分離方式を選んでExtract。 | 提供画面と [公式](https://help.suno.com/en/articles/13925185)。既存抽出があれば先に使用。 |
| Auto split | 分離方式でAuto split。複数パートの一括分離。 | Pro・Premier、最大12、50生成クレジット／回。 [公式](https://help.suno.com/en/articles/13925185) |
| Split from mix／楽器選択 | 楽器または声を選び、対象成分と残りの成分へ分ける。 | Upright Bassと残りの表示は提供画面。選択肢の全件は未確認。Pro・Premier、1 stem 10生成クレジット。 [公式](https://help.suno.com/en/articles/13925185) |
| Advanced split | 必要な楽器だけ選んで分離する。 | 約100楽器から選択、Premier限定、1 stem 10生成クレジット。 [公式](https://help.suno.com/en/articles/13925185) |
| WAV・MP3 | 承認後、分離結果のDownloadから形式を選ぶ。 | 提供画面で両形式を確認。利用範囲は [公式](https://help.suno.com/en/articles/13926081)。 |
| Fixed tempo／Follow tempo changes | ダウンロード画面で平均BPM固定、またはテンポ変化維持を選ぶ。 | 提供画面。取得済みファイルに適用された選択値は未確認。 |
| ダウンロード解除 | 鍵付きの曲は承認後にUnlock & continueを選ぶと曲単位で1枠使用。 | 提供画面で確認。解除の取消・枠返却機能は未確認。 |
| Pro・Premier／枠管理 | [ダウンロード運用](download_policy.md)を参照。 | 更新時に最新公式情報と実アカウントの表示を確認。 |

## 原本へのアクセス
公開範囲を確認の上、画像、音源、非公開曲IDと全文設定は社内原本で管理する。アクセス不能時の照会先は彩花CTO。社長への再提出依頼は原則行わない。

## 変更履歴
- 2026-12-06　FR-CTO-COO-20261206-008に基づき初版。
