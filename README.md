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

## 光学ズームを操作する（任意）

録画再生とは別のウィンドウで、ソラカメ Pro のレンズを操作します。**実機の倍率が変わり、他の視聴者とクラウド録画にも反映されます。** デモ用カメラの元の倍率を控えてください。録画再生だけなら以下の権限や操作は不要です。

- デバイス一覧に加え、[getSoraCamProDeviceSettingsDeviceV2](https://users.soracom.io/ja-jp/tools/api/reference/#/SoraCamV2/getSoraCamProDeviceSettingsDeviceV2) と [updateSoraCamProDeviceSettingsDeviceV2](https://users.soracom.io/ja-jp/tools/api/reference/#/SoraCamV2/updateSoraCamProDeviceSettingsDeviceV2) の SAM 権限が必要です（いずれも `SoraCamV2:` で始まります）。設定更新権限は倍率以外の設定も変更できるので、対象と権限を限定してください。
- Tkinter が使える Python を用意します。`.venv/bin/python -m tkinter` で確認用ウィンドウが開いたら閉じてください。

別のターミナルでこのリポジトリのディレクトリを開いて実行します。

```sh
.venv/bin/python scripts/optical-zoom.py --profile soracam-demo --camera 'デモ用カメラ'
```

起動時は設定を読み取ります。倍率ボタンを押すと `zoom` だけを更新し、API で再取得します。録画への反映には時間差があります。「元の倍率に戻す」またはウィンドウを閉じる操作で起動時の倍率に戻します。他の人による変更を検出した場合、上書きしません。通信断や強制終了で元に戻せない場合は、ソラカメビューワーで確認して戻してください。

実機を使わないテストは `.venv/bin/python -m unittest discover -s tests` で実行できます。
