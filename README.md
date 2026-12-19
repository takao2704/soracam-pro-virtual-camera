# ソラカメ Pro のクラウド録画を Mac の仮想カメラに出力する

SORACOM の公開 API で最新のクラウド録画を追っかけ再生し、映像を OBS Virtual Camera に出力する Python サンプルです。Zoom の設定プレビューで試せます。出力は 1280×720、20 fps 設定、音声なしです。受信した動画はメモリ上で処理します。

## 準備

- クラウド常時録画中のソラカメ Pro を用意し、録画タイムラインが現在時刻付近まで更新されていることを確認します。再生には[録画データのエクスポート可能時間](https://users.soracom.io/ja-jp/docs/soracom-cloud-camera-services/pro-overview/)を消費します。
- macOS 13 以降で [OBS Studio](https://obsproject.com/download) 30 以降をインストールし、初回は「仮想カメラ開始」から[カメラ拡張を許可](https://obsproject.com/kb/virtual-camera-troubleshooting)します。その後、仮想カメラを停止して OBS を終了します。
- Python 3.11 以降、Git、[SORACOM CLI](https://github.com/soracom/soracom-cli) を準備します。動作確認には Python 3.12 を使いました。
- SAM 認証キー形式のプロファイルを用意します。新規作成例は `soracom configure --profile soracam-demo` です。日本カバレッジで [SoraCamV2:listSoraCamDevicesV2 と SoraCamV2:getSoraCamProDeviceRecordingStreamV2](https://users.soracom.io/ja-jp/docs/sam/permission-names/) を実行できる権限が必要です。認証キーはホームディレクトリの `~/.soracom/<プロファイル名>.json` から読み取ります。接続先は日本カバレッジに固定しています。

## インストールと実行

```sh
git clone https://github.com/takao2704/soracam-pro-virtual-camera.git
cd soracam-pro-virtual-camera
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

プロファイルとカメラの表示名を置き換えます。指定した表示名に一致するカメラが 1 台必要です。

```sh
.venv/bin/python scripts/recording-camera.py \
  --profile soracam-demo \
  --camera 'デモ用カメラ' \
  --seconds 120
```

`Frames` が増えたら、Zoom Workplace の「設定」→「ビデオとエフェクト」で元のカメラを控え、「OBS Virtual Camera」を選びます。確認後は元のカメラに戻し、Ctrl+C で停止します。自動停止までの秒数は 1〜3600、既定値は 120 です。

## 動作と制約

- `recording age` は HLS の録画時刻から仮想カメラ出力までの秒数です。Mac の時計と録画側の時計の差を含みます。
- プレイリストの最新区間を取得し、遅れたフレームを飛ばします。ネットワーク状況により映像が飛ぶ場合があります。カメラの設定は変更しません。
- HTTP 404 や新着待ちで終了した場合は、録画が更新されているか確認し、再実行してください。開始時刻が 15 秒より古い区間は再生せず、新着が 25 秒間届かない場合は終了します。
