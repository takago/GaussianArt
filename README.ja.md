# GaussianArt v0.1.0

自然言語からLLMが設計する3次元芸術のための独立したCPU生成エンジンです．構造化JSONからの生成に加え，OpenAI互換APIを利用した自然言語からの作品設計・修正が可能です．独立したHTTP生成サービスとDocker構成を追加しました（Docker実動作は未確認）．日本語・英語の文字生成にも対応します．GaussianSplat-ServerとGaussianSplat-DotNetは変更しません．

## 導入と試験

Python 3.11以降（3.12〜3.13を推奨），Git，makeを使用します．日本語・英字のサンプル生成にはシステムフォントが必要です．

```sh
sudo apt install fonts-dejavu-core fonts-noto-cjk
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'
make test PYTHON=python
make demo PYTHON=python
```

`output/`に7作品のGLBを生成します．既存Viewerのディレクトリで以下を実行できます．`/path/to/GaussianArt`は展開先に変更してください．

```sh
./run.sh /path/to/GaussianArt/output/luminous-rosette.glb --controls
./run.sh /path/to/GaussianArt/output/celestial-helix.glb --controls
make quest-push-object MODEL=/path/to/GaussianArt/output/luminous-rosette.glb
```

## SPZ（静的作品）

公式SPZライブラリの固定リビジョンを利用します．Linuxでは必要に応じてC/C++コンパイラ，CMake，Python開発ヘッダ等のネイティブビルド依存を導入してください．既存Serverの変換環境と同じピンです．

```sh
python -m pip install -r requirements-spz.txt
make test PYTHON=python
gaussianart generate --design examples/prism-garden.json --output output/prism-garden.spz
```

SPZバインディングがない場合はSPZ出力のみ明示的に失敗します．GLB出力は利用できます．SPZの実エンコードは今回の準備環境で未検証です．

## 任意の作品を設計

```sh
gaussianart schema > schema.json
gaussianart validate --design examples/celestial-helix.json
gaussianart generate --design examples/celestial-helix.json --quality standard --output my-art.glb
```

JSONの形状・配色・反復・動きを編集してください．品質プリセットは個数上限であり，自動間引きではありません．上限を超えた場合は間隔・反復・粒子数等を見直します．既存の出力はCLIで`--force`を指定しない限り上書きしません．

Python API：

```python
from gaussianart import load_design, compile_design, write_glb
scene = compile_design(load_design('examples/celestial-helix.json'))
write_glb(scene, 'my-art.glb')
```

- [設計仕様](docs/DESIGN.md)
- [Server連携仕様案](docs/GENERATOR-API.md)
- [実施済み／未実施の試験](docs/VERIFICATION.md)

MITライセンスです．[LICENSE](LICENSE)を参照してください．

## LLMで作品を作る

```sh
cp -n .env.example .env
chmod 600 .env
# .env の接続先・モデル名・APIキーを編集
set -a; source .env; set +a
gaussianart generate --prompt "青白い光を放つ二重螺旋の周囲を金色の星が回転する" --motion animated --output output/stars.glb
gaussianart revise --design output/stars.glb.design.json --prompt "もっと繊細にして回転速度を半分にする" --output output/stars2.glb
```

JSON mode非対応のGatewayでは `GS_ART_LLM_RESPONSE_MODE=prompt` を試してください．`reasoning_effort=auto` はパラメータを送信しません．静的SPZには別途公式エンコーダが必要です．生成物とともに設計JSON・レポートを保存します．レポートには元の指示文が含まれるため，公開時は注意してください．dev2でGemma-4-26Bとの実通信と鑑賞をユーザが確認済みです．dev4では日本語文字入りのGLB生成をユーザが確認済みです．全ての描画条件での可読性は未検証です．詳細は [LLM設定と制約](docs/LLM.md) を参照してください．

## Independent Generator API / 独立生成サービス

詳しい起動・curl試験方法は[サービスガイド](docs/SERVICE.md)，連携仕様は[Generator API拡張案](docs/GENERATOR-API.md)を参照してください．`pip install -e '.[service,test]'`でサービス依存を導入し，専用の`GS_GENERATOR_KEY`を設定して`gaussianart-serve`を起動します．文字処理も利用できます．Serverとの連携は対応するテキスト・GLB拡張が必要です．

## 文字生成

```sh
gaussianart fonts
gaussianart generate --design examples/luminous-kanji.json --output output/kanji.glb
gaussianart generate --design examples/circular-script.json --output output/circle.glb
gaussianart generate --design examples/lab-logo.json --output output/logo.glb
```

`geometry.type=text`で日本語・英字・対応する記号，塗りつぶし・輪郭，横書き・縦配置・円周配置，奥行き付き文字を生成できます．既存のstyle・transform・repeat・animationを利用します．縦配置は文字を直立して並べる簡易方式です．高度な組版・任意フォント登録・文字単位の自動アニメーションは未対応です．詳細は[文字仕様](docs/TEXT.md)を参照してください．
