# Codex Tabs for VS Code

Windows 版 VS Code で、Codex のチャットをタブごとに開く非公式のカスタマイズです。

- エディター右上の Codex アイコンで新しいチャットを開きます。
- 左の「Codex チャット」に、Codex が返す履歴を更新順で表示します。
- 履歴を選ぶと一覧を残したまま会話が開きます。同じ会話を選ぶと既存のタブに戻ります。
- 一覧の「＋」で新規作成、更新ボタンで再読み込みができます。

## 動画で見る

- [操作デモを再生（27秒）](https://youtu.be/kx_YhyS2O8w)　VS Code でサンプル会話を切り替える様子を、アイコンの拡大表示とともに紹介します。
- [アニメで仕組みを見る（27秒）](https://youtu.be/TcQ8RxQ1mbA)　新規チャットと履歴の使い分け、同じ会話に戻るときのタブの動きを図解します。

## インストール

Windows 版 VS Code の標準プロファイル、公式の OpenAI Codex 拡張、Python 3.10 以降、Node.js が必要です。確認した組み合わせは VS Code 1.144.0 と Codex 26.1209.32027 です。ほかの版では内部構造の違いにより適用できない場合があります。

1. [最新版の ZIP](https://github.com/obake0000/codex-tabs-vscode/releases/latest/download/codex-tabs-vscode.zip) をダウンロードし、フォルダーに展開します。
2. 展開したフォルダーで「インストール.cmd」を実行します。コマンドの場合は `python -X utf8 install.py` を実行します。
3. VS Code で新しいウィンドウを開きます。既存のウィンドウでは、作業の完了後にコマンドパレットの「開発者: ウィンドウの再読み込み」を実行します。

## 元に戻す

同じフォルダーの「元に戻す.cmd」を実行するか、`python -X utf8 install.py --restore` を実行してウィンドウを読み込み直します。

## 仕組みと制限

インストーラーは、このユーザーの拡張フォルダーにある公式 Codex の package.json と out/extension.js を変更し、out/chat-list.js を追加します。元のファイルは %LOCALAPPDATA% 配下の CodexTabs にバージョンごとに保存します。公式拡張の更新で変更が消えたときは適合する版で再適用してください。

一覧は開いているフォルダー以外の履歴も含みます。追加コードは公式拡張の履歴取得と会話エディターを利用します。ソースと配布 ZIP に公式拡張本体や会話データは含みません。OpenAI、Microsoft の公式製品ではありません。
