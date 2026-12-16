# モード起点ホーム・3科目の公式過去問
隔離プレビューのみ。Homeは正式名称のA〜Dを記載し、未接続の教材は準備中。AやBに公式筆記原典を混ぜず、「その他の模試」で理論・電力・法規を選ぶ。Homeの大きな科目アイコンを撤去。模試選択に再開を重ねず、履歴でのみ再開する。理論の既存の記録・採点・図表・版は維持する。

新設の電力・法規の各公式過去問は令和6年度上期の公開筆記。同じUIを選べるが、受験中の科目は変えない。各科目の履歴・分析はタブで切り替える。既存の端末保存型の同じ仕組みを利用し、科目ごとの記録を間違って開かないよう識別する。法規の原典の出題基準日は当時の令和6年4月1日。単純な現行化は行わない。解説は新規作成していない。
- Power 17 large / 20 slots / 90 min, Law 13 / 16 / 65 min, 100 each. B is required for both.
- Official text/typesetting and independently drawn diagrams served only to the existing entitled sample. No PDFs embedded, no answer exposure before submission.

Rebuild with Python standard library only:
    python experimental/mobile-zero/modes-and-r6/build.py PREVIOUS_WORKER.mjs OUT.mjs --private PRIVATE_VERIFIED_PACKETS
The prior Worker is pinned by hash. The private packet directory has the checked native paper rows and independent answer index; none of these inputs or outputs is included or authorized for public Git. Without --private, produces only the mode/History UI patch. Never apply this build to the production worker, main or the Astra baseline.
