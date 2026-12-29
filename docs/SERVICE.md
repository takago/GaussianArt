# GaussianArt Generation Service

Serverとは別プロセスとして起動します．LLMは外部のOpenAI互換APIです．生成処理はCPUのみで動きます．文字処理も利用できます．Server側の新しい魔法陣モデルIDとパラメータの対応は別途必要です．

## ネイティブ起動（Linux）

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[service,test]'
# 静的SPZも提供する場合だけ（公式固定リビジョン，C++ビルド依存が必要）
python -m pip install -r requirements-spz.txt
make test PYTHON=python
cp -n .env.example .env
chmod 600 .env
```

既存の`.env`を使用する場合はLLM設定を引き継ぎ，`GS_GENERATOR_KEY`を追加してください．専用キーの生成例（既にある場合は上書きしない）:

```sh
# キーを設定していない場合に一度だけ実行
printf '\nGS_GENERATOR_KEY=%s\n' "$(python -c 'import secrets; print(secrets.token_urlsafe(32))')" >> .env
```

LLMを使用する場合はURL，モデルID，キー等を編集し，起動します．URLとモデル名を両方空欄にすると魔法陣専用サービスとして起動できます．カレントディレクトリの`.env`を起動時に読み込み，定義済みの設定は環境変数より優先します．変更後は再起動してください．`--env-file PATH`と`--no-env-file`も利用できます．curl試験はシェル変数を使用するため別途読み込みます．

```sh
gaussianart-serve --host 127.0.0.1 --port 8103
```

## Docker（未ビルド・未稼働のレシピ）

同じ`.env`を用います．Dockerコンテナから到達できるLLM URLに設定してください．コンテナ内のlocalhostはホストではありません．ComposeはLinuxホストのシステムCAバンドルを既定で読み取り専用マウントし，コンテナ内の`SSL_CERT_FILE`から参照します．Debian/Ubuntu/Mintの既定パスは`/etc/ssl/certs/ca-certificates.crt`です．学内CA等はホストで信頼済みとして登録してください．別のホストパスの場合は`.env`の`GS_ART_HOST_CA_FILE`を指定します（例：`/etc/pki/tls/certs/ca-bundle.crt`）．ファイルはコンテナの非rootユーザが読める必要があります．存在しないパスはディレクトリとして作成せず起動エラーになります．`GS_ART_LLM_CA_FILE`が未設定または空欄ならシステムCAを使用し，明示指定すると従来通りコンテナ内の独自CAファイルを優先します．独自CAは別途読み取り専用でマウントしてください．証明書検証とホスト名検証は既定で有効です．閉域の開発環境に限り `.env` に `GS_ART_LLM_VERIFY_TLS=0` を明示すると，外部LLMへの接続だけで両方を無効化できます．CA指定は無効化中は使用されません．中間者攻撃を防げないため，信頼済みCAを優先してください．変更後はコンテナを再作成します．HTTPの使用は閉域開発環境に限り明示設定してください．

```sh
docker compose config --quiet
docker compose up -d --build
docker compose logs -f gaussianart
```

ホストCAの更新（バンドルの置換を含む）や`.env`の変更後は`docker compose up -d --force-recreate`で再作成してください．イメージの再ビルドは不要ですが，保持中のジョブは失われます．Dockerfile単体で起動する場合はホストCAのマウントと`SSL_CERT_FILE`の設定を自分で行います．

既定のホスト側バインドは127.0.0.1:8103．別コンテナや別ホストから利用する場合は適切な閉域ネットワークとTLS終端・ファイアウォールを構成してください．Serverの署名鍵・APIキー・データボリュームをマウントしません．公式SPZバインディングを含むCPUイメージをビルドする設計ですが，実際のビルドは未確認です．`docker compose stop`で停止します．

## API動作確認

Generation APIではジョブIDをサービスが発行します．任意の`Idempotency-Key`ヘッダは再送専用です．v0.1.3以前のクライアント指定job_idは受け付けません．`/v1`のパスは維持しますが，クライアントの更新が必要です．

別端末で同じ`.env`を読み込みます．キーの値をログ・共有文書に貼らないでください．

```sh
set -a; source .env; set +a
BASE=http://127.0.0.1:8103
curl -fsS "$BASE/health"
curl -fsS "$BASE/v1/info" -H "Authorization: Bearer $GS_GENERATOR_KEY" | python -m json.tool
JOB=$(curl -fsS "$BASE/v1/jobs" -H "Authorization: Bearer $GS_GENERATOR_KEY" \
  --form-string 'model=gaussianart-animated' \
  --form-string 'prompt=青と金の光で構成された回転する立体魔法陣' \
  --form-string 'quality=standard' | python -c 'import json,sys; print(json.load(sys.stdin)["id"])')
# completedになるまで繰り返す．failed/cancelledなら結果を取得しない．
curl -fsS "$BASE/v1/jobs/$JOB" -H "Authorization: Bearer $GS_GENERATOR_KEY" | python -m json.tool
mkdir -p output
curl -fsS "$BASE/v1/jobs/$JOB/result" -H "Authorization: Bearer $GS_GENERATOR_KEY" -o output/service-art.glb
sha256sum output/service-art.glb
# 状態に記載されたSHA-256・バイト数と照合してから利用する．
curl -fsS -X DELETE "$BASE/v1/jobs/$JOB" -H "Authorization: Bearer $GS_GENERATOR_KEY"
```

`gaussianart-static`が`/v1/info`に存在する場合は，そのモデルを指定してSPZを生成できます．出力ファイル名を`.spz`にしてください．

## 運用上の制限

1プロセス・1生成スレッド．1つの専用サービスキーが信頼境界です（多テナント隔離なし）．ジョブと生成済みバイト列は揮発性メモリに保持し，再起動で消失します．最大100件，待機・実行中16件，結果1件16 MiB，保持結果合計128 MiB．保持容量不足時は新規生成結果を失敗とし，既存結果は削除しません．完了後TTLは既定3600秒，`--ttl`で変更可能．生成時間制限は既定1800秒，`--timeout`で変更可能ですが，LLM通信中の強制中断ではなく協調的な制限です．キャンセルは即座に状態に反映され，非ストリーミングでは実行中の通信が戻るまで次の仕事は開始しません．SSEでは受信行の前後でキャンセル・期限を確認し，応答を閉じます．無通信中はソケットのタイムアウトまで待つ場合があります．実行スレッドが解放されるまでDELETEは409になる場合があります．Uvicornの複数workerは使わないでください．インターネットへの直接公開を想定しません．公開healthは生存確認のみです．生成サービスは署名せず，カタログ側で形式検証・SHA-256・署名を実施してください．

サムネイル，カメラ，リモートからの作品修正・設計JSON取得は未提供です．CLIの`revise`は従来通り利用できます．

## 文字生成

自由生成のテキスト指示に文字を含められます．魔法陣専用モデルでは文字列を直接指定します．DockerfileにNoto CJK・DejaVuを追加しました．ネイティブ起動前には `sudo apt install fonts-dejavu-core fonts-noto-cjk` と `gaussianart fonts` を実行してください．詳細：[文字仕様](TEXT.md)．

LLMへのSSE接続は既定で有効です（`GS_ART_LLM_STREAM=1`）．非対応の場合は `.env` で `0` を指定し，再起動してください．クライアント向けGeneration APIは引き続きジョブの状態をポーリングします．詳細：[ストリーミング](STREAMING.md)．

## 魔法陣生成と推論レベル

```sh
JOB=$(curl -fsS "$BASE/v1/jobs" -H "Authorization: Bearer $GS_GENERATOR_KEY" \
  --form-string 'model=gaussianart-circle-animated' \
  --form-string 'style=lotus' --form-string 'text=南無阿弥陀仏' \
  --form-string 'quality=high' | python -c 'import json,sys; print(json.load(sys.stdin)["id"])')
```

LLM演出を追加するときだけ `--form-string 'prompt=黄金と紫の光'` を追加します．LLMのURL・モデル・APIキー・推論レベルはサービス側の`.env`でのみ管理します．設定変更後はサービスを再起動してください．詳細は[Generation API仕様](GENERATOR-API.md)を参照してください．WebUI・作品カタログ・配信はGaussianSplat-Server側の役割です．
