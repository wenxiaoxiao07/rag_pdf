# 共用服务器上的安装与运行（不影响他人）

目标：**不用 sudo、不写任何系统目录、不占用共享 `/tmp`、所有产物都在你自己的目录里。**

## 目录约定

全部落在你上传的这份代码目录（下称 `$PROJECT`，例如 `~/work/rag_pdf_cloud`）内：

| 内容 | 默认位置（系统） | 本方案位置 |
|---|---|---|
| Python 环境 | 系统 / conda | `$PROJECT/.venv` |
| 需要时自带的 Python | — | `$PROJECT/.python`（uv 托管，仅当系统 Python <3.10） |
| pip 缓存 | `~/.cache/pip` | `$PROJECT/.pipcache` |
| uv 缓存 | `~/.cache/uv` | `$PROJECT/.uvcache`（装完自动清空） |
| Docling 模型 | `~/.cache/huggingface` | `$PROJECT/.hf`（约 500 MB） |
| 临时文件 | `/tmp`（**共享，容易被占满**） | `$PROJECT/.tmp` |
| 处理产物 | — | `$PROJECT/data/paper_cache/<paperId>/` |

`/tmp` 那条是关键：torch 和 docling 解包时会往临时目录写几百 MB，共用机器的
`/tmp` 常有人被写满。脚本里 `export TMPDIR=$PROJECT/.tmp` 把它挡住。

## 步骤

### 1. 上传

```bash
# 本地
scp rag_pdf_cloud_bundle.zip 你@服务器:~/work/
# 服务器
cd ~/work && unzip -q rag_pdf_cloud_bundle.zip -d rag_pdf_cloud && cd rag_pdf_cloud
mkdir -p data && cp /path/to/your/*.pdf data/
```

### 2. 安装（不用 sudo）

```bash
bash deploy/setup_user.sh                # CPU 版 torch，约 1.5 GB，先看效果
# 或
WITH_CUDA=1 bash deploy/setup_user.sh    # 加 CUDA 版 torch，多约 2.5 GB
```

脚本会：

1. 找系统里 >=3.10 的 Python；**没有就用 uv 在 `$PROJECT/.python` 里装一个**（不需要 sudo）；
2. 在 `$PROJECT/.venv` 建环境，所有缓存/临时目录指向项目内；
3. 用 uv 装 `docling==2.147.0 + pypdf + fonttools`（uv 按本机平台解析依赖，比 Windows 导出的锁文件更通用）；
4. 需要 GPU 时再替换 CUDA 版 torch；
5. 装完清空 uv 缓存，打印各目录占用。

RAG/后端还依赖 `numpy`、`transformers`、`fastapi`、`uvicorn`、`httpx`；当前项目 `.venv`
已包含，但 `setup_user.sh` 还没有把它们写进安装步骤（见 `doc/项目状态.md` P4）。
新环境可补：

```bash
uv pip install numpy transformers fastapi uvicorn httpx
```

> 为什么不用 `pip` 直接装：pip 在 docling 的依赖树上会长时间回溯（本地实测 15 分钟
> 零网络活动、纯 CPU 空转）。uv 约 3 分钟。

### 3. 自检（确认没写到别人那儿）

```bash
bash deploy/check_isolation.sh
```

会打印每个变量指向哪里、各目录占用，以及 `/tmp` 里有没有你的残留。全部 OK 再往下。

### 4. 先跑 1 篇看效果

```bash
# 正式入库（写 data/paper_cache）
python -m utils.read_utils --dir data --limit 1 --cache data/paper_cache --prefer auto

# 或只做解析质量评测（写 eval/work，不碰正式数据集）
bash deploy/run.sh --limit 1
```

第一次会下载模型（版面 164 MB + 表格 342 MB）。国内网络慢就：

```bash
export HF_ENDPOINT=https://hf-mirror.com
```

### 5. 看「每一步做了什么」

```bash
source .venv/bin/activate
python -m utils.read_utils --dir data --limit 3
```

```
✓ usenixsecurity24-deng
  第1步 解析  paper.md   页=19  解析器=docling  用时=52.3s
  第2步 切块  chunk.json 块=66  平均=1080字  最大=1200字  标题行=26  用时=0.1s
  产物目录：data/paper_cache/usenixsecurity24-deng
```

`data/paper_cache/<paperId>/` 下就是最终结果：`paper.md`、`chunk.json`、`result.json`。

### 6. 批量入库

```bash
python -m utils.read_utils --dir data --cache data/paper_cache --prefer auto
```

解析质量评测/回传（可选，产物不是正式数据集）：

```bash
bash deploy/run.sh
python eval/collect_results.py      # 打成 results_bundle.zip
```

### 7. RAG 索引与服务

```bash
python -m rag.build_index
python -m rag.query "多智能体系统有哪些安全防护技术？" --top-k 5
python eval/run_rag_eval.py --validate-only
uvicorn server.main:app --host 127.0.0.1 --port 8000
```

Backend API/SSE 细节见 [../doc/backend.md](../doc/backend.md)；RAG 配置见
[../doc/rag.md](../doc/rag.md)。

## 共用机器的礼貌

| 事项 | 做法 |
|---|---|
| GPU | 先 `nvidia-smi` 看你那张卡是否空闲，然后 `CUDA_VISIBLE_DEVICES=3 bash deploy/run.sh` 显式指定，不要让它默认占 0 号卡 |
| CPU | 脚本默认 `OMP_NUM_THREADS=4`，机器空闲时可以调大 |
| 磁盘配额 | 装完跑 `du -sh .venv .hf`；`.uvcache`/`.pipcache` 可随时删 |
| 长任务 | 用 `nohup` 或 `tmux`，别挂在登录 shell 上 |
| 端口 | 本方案不起任何服务、不监听端口 |

## 常见问题

**Q：系统 Python 是 3.8，装不上 docling（要求 >=3.10）**
`setup_user.sh` 会检测到并自动用 uv 装 3.12 到 `$PROJECT/.python`，不影响系统。

**Q：`uv` 装到了 `~/.local/bin`，算影响别人吗？**
那是你自己的家目录，别人看不到；也可以手动 `pip install --user uv`。

**Q：模型下载很慢或失败**
设 `HF_ENDPOINT=https://hf-mirror.com` 重试。模型只有第一次要下，缓存在 `$PROJECT/.hf`。

**Q：想确认真的没写系统目录**
```bash
bash deploy/check_isolation.sh
# 或者装完后看一眼
du -sh ~/.cache/pip ~/.cache/uv ~/.cache/huggingface 2>/dev/null
```
这三个应该是安装前后的差值接近 0（因为我们把缓存都指到项目内了）。

**Q：只想快速看转换质量，不想下 500 MB 模型**
先跑 `bash deploy/run.sh --prefer pypdf --limit 1`，几秒出结果，用来对比 baseline；
Docling 的差异要下模型才能看到。
