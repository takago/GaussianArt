# GaussianArt

**想像を，動く3次元Gaussianアートへ．**

[English](README.md) · [リリース](https://github.com/takago/GaussianArt/releases) · [設計仕様](docs/DESIGN.md) · [Generation API](docs/GENERATOR-API.md)

![MIT License](https://img.shields.io/badge/license-MIT-blue) ![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-blue) ![CPU](https://img.shields.io/badge/generation-CPU-green) ![GLB and SPZ](https://img.shields.io/badge/output-GLB%20%7C%20SPZ-blue)

GaussianArtは，自然言語から動く立体芸術作品，発光文字，魔法陣，抽象彫刻などを生成する，オープンソースの **LLM駆動型・手続き的3D Gaussian Splatting生成エンジン** です．

画像から3D形状を復元したり，ニューラル表現を最適化したりするのではなく，LLMが作品を構造化JSONとして設計し，GaussianArtがCPU上でその設計をGaussian形状とアニメーションに変換します．拡散モデル，学習，3D最適化は不要です．手動設計ではLLMも不要です（外部LLMの推論に必要な計算資源は別です）．

**Docker：** Composeは既定でLinuxホストのCA証明書バンドルを参照し，TLS・ホスト名検証を有効にします．閉域の開発環境に限り `GS_ART_LLM_VERIFY_TLS=0` でLLM接続の両検証を明示的に無効化できます．[サービス設定](docs/SERVICE.md)を参照してください．

**Generation API（v0.1.4）：** サーバ発行のジョブIDと任意の`Idempotency-Key`に変更しました．`/v1`のパスとプロトコル識別子は維持しますが，v0.1.3以前の要求形式とは非互換です．クライアントの更新が必要です．

**v0.1.3の新機能：** 円周文字を自動配置する6種類の魔法陣，任意のLLM演出，生成済み7作品，一括Plannerへの統一，Generation APIの拡張．

**v0.1.2からの機能：** `.env`の自動読み込みと，`GS_ART_OVERWRITE=1`による出力の上書き設定．CLIで生成する際に`source .env`は不要です．

## どのような作品を作れるか

| サンプル | 内容 | 設計データ |
| --- | --- | --- |
| Celestial Helix | 光る螺旋の立体彫刻 | [JSON](examples/celestial-helix.json) |
| Luminous Rosette | 幾何学的な装飾模様 | [JSON](examples/luminous-rosette.json) |
| Prism Garden | 静的な抽象彫刻 | [JSON](examples/prism-garden.json) |
| Burst Study | 拡大・移動する立体表現 | [JSON](examples/burst-study.json) |
| Luminous Kanji | 奥行きのある発光漢字 | [JSON](examples/luminous-kanji.json) |
| Circular Script | 円周文字と幾何学装飾 | [JSON](examples/circular-script.json) |
| Lab Logo | 日本語と英字の立体ロゴ | [JSON](examples/lab-logo.json) |

7作品の設計データを同梱しています．これらはLLMが選択するテンプレートではなく，編集可能な独立した設計例です．`make demo`でLLMを使わずにGLBを生成できます．

## すぐに鑑賞できる作品集

リポジトリとソースアーカイブの[samples/](samples/README.md)に，標準品質のアニメーション付きGLBを7作品同梱しています．対応ViewerがあればPython・LLM・フォントの導入は不要です．6種類の魔法陣と研究室ロゴの設計JSON，SHA-256一覧も付属します．高品質版はローカルで再生成できます．

## 特徴

- **自然言語から3D生成**：OpenAI互換APIを通じてローカルまたはクラウドのLLMを利用し，新規設計や作品の修正が可能．
- **手続き的な幾何形状**：曲線，螺旋，球，リング，粒子群，文字など9種類のプリミティブと放射状・直線状の反復．
- **空間文字表現**：日本語・英字・対応記号，塗りつぶし・輪郭，横書き・縦配置・円周配置，奥行き付き文字．
- **色彩と動き**：色勾配，半透明の光輪，回転・公転・上下運動・脈動・明示的なループキーフレーム．
- **編集可能な設計**：JSONの保存・編集・オフライン再生成，シード付きサンプリング．
- **制約付き生成**：設計とGaussian数上限を検証し，LLMが生成する任意のプログラムは実行しない．
- **柔軟な利用方法**：CLI，Python API，独立したGeneration API，Docker構成．

## システム構成

```mermaid
flowchart TD
    P["自然言語による指示"] --> L["OpenAI互換LLM"]
    L --> J["構造化設計JSON"]
    M["手動で作成したJSON"] --> J
    J --> V["スキーマ・形状・個数制限の検証"]
    V --> C["GaussianArt CPU生成エンジン"]
    C --> G["Gaussian GLB：静的・動的"]
    C --> S["SPZ：静的・追加エンコーダ"]
    G --> W["Gaussian対応Viewer"]
    S --> W
```

LLMは形状，文字，色彩，配置，動きを設計し，GaussianArtは数学的な形状生成とファイル出力を担当します．生成エンジンはLLMや他のGaussianSplatプロジェクトから独立しています．

## クイックスタート — LLMなしで作品を生成する

以下はDebian，Ubuntu，Linux Mint向けの手順です．Python 3.11以降（3.12〜3.13推奨）が必要です．

```bash
sudo apt install git make python3-venv fonts-dejavu-core fonts-noto-cjk
git clone https://github.com/takago/GaussianArt.git
cd GaussianArt
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .

gaussianart --version
gaussianart fonts
mkdir -p output
gaussianart generate --design examples/luminous-rosette.json --output output/rosette.glb
```

全7作品の生成：

```bash
make demo PYTHON=python
```

生成先は`output/`です．`make demo`は同名のサンプル出力を上書きします．

### 作品を鑑賞する

`KHR_gaussian_splatting`とノードアニメーションに対応したViewerを使用します．例えば[GaussianSplat-DotNet](https://github.com/takago/GaussianSplat-DotNet)が利用できます．一般的なメッシュ専用GLB ViewerではGaussian形状を表示できない場合があります．

ViewerのREADMEに従ってセットアップした後，Viewerのディレクトリで実行します．パスは実際の展開先に置き換えてください．

```bash
./run.sh /absolute/path/to/GaussianArt/output/luminous-rosette.glb --controls
```

Quest Viewerをセットアップ済みの場合は，オブジェクト転送も利用できます．

```bash
make quest-push-object MODEL=/absolute/path/to/GaussianArt/output/luminous-rosette.glb
```

## 自然言語から作品を生成する

### 1．LLMの設定

```bash
cp -n .env.example .env
chmod 600 .env
```

`.env`に実際の接続先，モデルID，APIキーを記入します．

```dotenv
GS_ART_LLM_BASE_URL=https://your-gateway.example/v1
GS_ART_LLM_MODEL=your-model-id
GS_ART_LLM_API_KEY='your-api-key'
GS_ART_LLM_RESPONSE_MODE=json_object
GS_ART_LLM_REASONING_EFFORT=auto
```

実行するたびにカレントディレクトリの`.env`を読み直します．記載された設定は環境変数より優先されます．`--env-file PATH`で別ファイルを指定でき，`--no-env-file`で環境変数のみを使用できます．

URLにはAPIプレフィックス（通常`/v1`）を含め，`/chat/completions`は含めません．JSON mode非対応のLLMでは`GS_ART_LLM_RESPONSE_MODE=prompt`に変更します．`json_schema`モードの対応状況は接続先に依存します．`reasoning_effort=auto`ではパラメータを送信しません．APIキーをGitに登録しないでください．TLS，タイムアウトなどは[LLM設定](docs/LLM.md)を参照してください．

### 2．動く立体芸術作品を作る

```bash
gaussianart generate \
  --prompt '青白く光る三重螺旋の周囲を金色の星々がゆっくり公転する幻想的な作品を作ってください．' \
  --quality standard --motion animated \
  --output output/stars.glb
```

LLMによる生成では，GLBに加えて`stars.glb.design.json`（編集可能な設計），`stars.glb.report.json`（生成情報と元の指示文）が保存されます．

### 3．自然言語で作品を修正する

```bash
gaussianart revise \
  --design output/stars.glb.design.json \
  --prompt 'もっと繊細にして紫色を加え，回転速度を遅くしてください．' \
  --output output/stars-v2.glb
```

設計JSONを直接編集すれば，LLMなしで再生成できます．

```bash
gaussianart generate --design output/stars.glb.design.json --output output/stars-offline.glb
```

既定では生成に成功すると既存の通常ファイルを上書きします．設計JSON・レポートも更新されます．`.env`で`GS_ART_OVERWRITE=0`にするか，`--no-overwrite`を指定すると既存出力を保護できます．`--force`は設定に優先します．入力ファイルとシンボリックリンクは保護されます．指示文や設計データの公開時には個人情報等が含まれていないことを確認してください．

## 一括設計とストリーミング

作品全体の設計を一度に生成・検証し，設計の検証に失敗した場合だけ回数制限付きで修正を要求します．レイヤごとの分割生成や自動切り替えは行いません．SSEは既定で有効です．非対応のLLM環境では`GS_ART_LLM_STREAM=0`に変更してください．TRACEを有効にすると進捗と計測情報を確認できます．

```dotenv
GS_ART_LLM_STREAM=1
GS_ART_LLM_TRACE=1
# JSON modeに非対応の場合
GS_ART_LLM_RESPONSE_MODE=prompt
```

v0.1.3から一括設計（direct）に統一しました．既存の`.env`から`GS_ART_LLM_PLANNING_MODE`を削除できます．旧値`staged`，`auto`は警告を表示してdirectとして扱います．レポートの`planning_mode: direct`は互換性のため維持します．詳細は[LLM設定](docs/LLM.md)と[ストリーミング](docs/STREAMING.md)を参照してください．

## 立体文字・魔法陣・ロゴ

```bash
gaussianart generate \
  --prompt '「天地創造・星光月影」という文字を円周上に配置した青と金の回転する魔法陣を作ってください．' \
  --quality high --motion animated --output output/magic-circle.glb

gaussianart generate --design examples/lab-logo.json --output output/logo.glb
```

システムフォントから文字を通常のGaussian形状に変換するため，フォントファイルやテクスチャを出力に埋め込む必要はありません．登録名は`sans`，`serif`，`mono`，`sans_jp`，`serif_jp`です．`gaussianart fonts`で導入状況を確認できます．LLMが指示どおりの文字列を出力したかは目視確認してください．円周文字は自動的に円周全体へ均等配置されるわけではありません．詳細は[文字仕様](docs/TEXT.md)を参照してください．

## 設計と品質設定

| 品質 | 最大Gaussian数 |
| --- | ---: |
| `draft` | 5,000 |
| `standard` | 20,000 |
| `high` | 50,000 |
| `ultra` | 100,000 |

反復と光輪用Gaussianも上限に含まれます．自動間引きの設定ではなく，生成可能な個数の上限です．不正な設計や上限超過はエラーになります．

```bash
gaussianart schema > schema.json
gaussianart validate --design examples/celestial-helix.json
```

幾何形状，色，座標変換，動きの詳細は[設計仕様](docs/DESIGN.md)を参照してください．

## 出力形式

| 形式 | 動き | 備考 |
| --- | --- | --- |
| GLB | 静的・動的 | 自己完結型float32 SH0 GaussianとノードTRSアニメーション |
| SPZ v4 | 静的のみ | 別途公式エンコーダが必要 |

SPZを利用する場合は固定リビジョンのエンコーダを導入します．C++コンパイラ，CMake，Python開発ヘッダなどが必要になる場合があります．

```bash
python -m pip install -r requirements-spz.txt
gaussianart generate --design examples/prism-garden.json --output output/prism-garden.spz
```

## Python APIへの組み込み

設計データから直接生成：

```python
from gaussianart import load_design, compile_design, write_glb

scene = compile_design(load_design("examples/celestial-helix.json"))
write_glb(scene, "art.glb")
```

LLMを利用する場合：

```python
from gaussianart import LLMConfig, OpenAIPlanner, plan_design, write_glb

planner = OpenAIPlanner(LLMConfig.from_env())
result = plan_design("回転する星の王冠", planner, motion="animated")
write_glb(result.scene, "stars.glb")
```

## GaussianArt Generation Service

GaussianArtはBearer認証，ジョブキュー，キャンセル，結果取得，SHA-256情報を備えた独立サービスとして起動できます．CLIと同じ生成エンジンを使用します．

```bash
python -m pip install -e '.[service]'
# 前述の手順で.envにLLM接続情報を設定する．
# GS_GENERATOR_KEYが未設定の場合に一度だけ専用キーを生成する．
printf '\nGS_GENERATOR_KEY=%s\n' "$(python -c 'import secrets; print(secrets.token_urlsafe(32))')" >> .env
gaussianart-serve --host 127.0.0.1 --port 8103
```

サービスは起動時に設定を読み込みます．変更後はサービスを再起動してください．以下のcurl試験のみシェル変数の読み込みが必要です．

別の端末で同じディレクトリに移動し，仮想環境を有効にして実行します．

```bash
set -a; source .env; set +a
BASE=http://127.0.0.1:8103
curl -fsS "$BASE/health"
curl -fsS "$BASE/v1/models" -H "Authorization: Bearer $GS_GENERATOR_KEY"
JOB=$(curl -fsS "$BASE/v1/jobs" -H "Authorization: Bearer $GS_GENERATOR_KEY" \
  --form-string 'model=gaussianart-animated' \
  --form-string 'prompt=光り輝く回転彫刻' --form-string 'quality=standard' | python -c 'import json,sys; print(json.load(sys.stdin)["id"])')
curl -fsS "$BASE/v1/jobs/$JOB" -H "Authorization: Bearer $GS_GENERATOR_KEY"
# 状態がcompletedになるまで繰り返す．failed/cancelledなら取得しない．
mkdir -p output
curl -fsS "$BASE/v1/jobs/$JOB/result" -H "Authorization: Bearer $GS_GENERATOR_KEY" -o output/service-art.glb
```

動的モデルはGLBを返します．静的モデル`gaussianart-static`はSPZバインディングが導入されている場合のみ公開されます．取得した結果のサイズとSHA-256をジョブ情報と照合してください．ジョブは揮発性で生成ワーカーは1つです．信頼できるネットワーク内での利用を想定し，インターネットへの直接公開は想定していません．

魔法陣生成には `gaussianart-circle-animated` と（SPZ導入時）`gaussianart-circle-static` を利用できます．`style`，`text`，任意の `center_text`，`repeat` を指定します．`prompt` を省略すればLLMを使用しません．LLM URLとモデル名を両方空欄にすれば魔法陣専用サービスとして起動します．推論レベル `GS_ART_LLM_REASONING_EFFORT` を含むLLM設定は`.env`で管理し，ジョブ単位では変更できません．サービスの設定変更後は再起動してください．詳細は[Generation API](docs/GENERATOR-API.md)と[サービスガイド](docs/SERVICE.md)を参照してください．WebUI・作品管理・配信はGaussianSplat-Server側の役割です．新モデルのServer連携は別途対応します．

### Docker

CPU用DockerfileとCompose構成を同梱しています．同じ`.env`を利用し，LLM接続先にはコンテナ内から到達できるアドレスを指定します．ComposeはLinuxホストのシステムCAバンドル（Debian/Ubuntu/Mintでは`/etc/ssl/certs/ca-certificates.crt`）を既定で読み取り専用マウントし，`SSL_CERT_FILE`で参照します．追加設定は不要です．`GS_ART_LLM_CA_FILE`は未設定または空欄にしてください（明示設定した独自CAは優先されます）．ホストのCAバンドルが別パスの場合のみ`GS_ART_HOST_CA_FILE`を指定します．証明書とホスト名の検証は既定で有効です．開発用の無効化よりも信頼済みCAの登録を優先してください．CA更新や設定変更後は`docker compose up -d --force-recreate`でコンテナを再作成してください（保持中のジョブは失われます）．

```bash
docker compose config --quiet
docker compose up -d --build
docker compose logs -f gaussianart
```

既定のホスト側バインドは`127.0.0.1:8103`です．起動・運用上の制限・ジョブ操作の詳細は[サービスガイド](docs/SERVICE.md)と[API仕様](docs/GENERATOR-API.md)を参照してください．Docker実動作は未検証です．

## 関連プロジェクト

| プロジェクト | 役割 |
| --- | --- |
| [GaussianSplat-DotNet](https://github.com/takago/GaussianSplat-DotNet) | Linux・QuestでのGaussian描画・鑑賞 |
| [GaussianSplat-Server](https://github.com/takago/GaussianSplat-Server) | コンテンツ管理・配信．テキスト・GLB Generation API拡張による連携を想定 |

GaussianArtの生成エンジンは両プロジェクトから独立しています．Serverとの連携には対応する拡張が必要であり，統合動作は未検証です．

## 開発と現在の制限

```bash
python -m pip install -e '.[service,test]'
make test PYTHON=python
make benchmark PYTHON=python
```

各リリースの試験結果は検証記録を参照してください．開発中には実LLMによる日本語文字入り作品も生成されています．SPZ実エンコード，Docker実動作，Serverとの統合試験は今後の確認項目です．詳細は[検証記録](docs/VERIFICATION.md)を参照してください．

GaussianArtは抽象芸術や空間文字などの手続き的生成を対象とし，写実的な3D復元を目的とするものではありません．動きはノード単位のTRSであり，Gaussian単位の変形や物理シミュレーションではありません．発光表現は半透明の光輪であり，実際の光源やブルームではありません．文字は簡易配置であり，高度な組版には未対応です．

## 詳細ドキュメント

- [設計仕様](docs/DESIGN.md)
- [LLM設定・API](docs/LLM.md)
- [文字生成](docs/TEXT.md)
- [サービスガイド](docs/SERVICE.md)
- [Generation API仕様](docs/GENERATOR-API.md)
- [検証記録](docs/VERIFICATION.md)

## ライセンス

[MIT](LICENSE)．

## パラメトリック魔法陣

`circle` は自由生成の `generate` とは別の，文字と構造を確定的に配置するモードです．LLMは不要です．

```bash
gaussianart circle --style lotus --text '南無阿弥陀仏' --quality high --output output/amida.glb
```

スタイルは `lotus`（蓮華），`summoning`（六芒星），`celestial`（立体光輪），`oriental`（陰陽・八卦風），`cyber`（電子回路風），`alchemy`（五芒星）です．文字の反復とサイズはフォントの字幅から自動計算します．`--repeat N`（1〜64）は明示指定です．帯に収まらない指定はエラーになります．中央文字は `--center-text` で追加できます（短い文字向け）．`--seed` の既定値は42です．

```bash
gaussianart circle --style celestial --text 'TAKAGO LABORATORY' --center-text '鷹合研究室' --output output/lab.glb
gaussianart circle --style lotus --text '南無阿弥陀仏' --prompt '黄金と青白い光，ゆっくり回転' --output output/amida-theme.glb
```

`--prompt` を指定した場合のみ，既存の `.env` 設定でLLMに配色（3色），静的な光輪の強さ，周期，回転方向，拡大縮小による脈動を問い合わせます．LLMは文字列や幾何学構造を変更できません．不正な応答は既定の試行回数まで再試行し，失敗時は既存作品を保持します．光の強度を時間変化させるアニメーションではありません．

出力は従来と同じGLB（既定は16秒のループ）と `.design.json` / `.report.json` です．静止SPZには `--motion static` が必要です．`--quality high`（既定）または `ultra` を推奨します．`draft` は細部を省略します．通常の設計JSONとして再コンパイルできます．全6種類の生成は `bash tools/circle-examples.sh` で実行できます．上書きは既定で有効です．保護するには `GS_ART_OVERWRITE=0` または `--no-overwrite` を使用します．Generation APIからも同じ魔法陣を生成できます．
