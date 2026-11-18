# 云端 GPU 节点补充说明

通用的「不用 sudo、所有缓存/产物留在项目内」安装步骤见
[README_SHARED_SERVER.md](README_SHARED_SERVER.md)。本文件只列 GPU 节点相关的差异
和当前项目的实际命令。

## 安装（GPU）

```bash
# 先确认节点 CUDA 版本，选对应索引：cu126 / cu124 / cu121
TORCH_INDEX=https://download.pytorch.org/whl/cu126 bash deploy/setup.sh

# 或共用服务器方案：
WITH_CUDA=1 bash deploy/setup_user.sh
```

首次运行 Docling 会下载版面模型（约 164 MB）和表格模型（约 342 MB）；国内网络慢时：

```bash
export HF_ENDPOINT=https://hf-mirror.com
```

## 冒烟测试（1 分钟）

```bash
source .venv/bin/activate
export HF_HOME=$PWD/.hf HF_HUB_CACHE=$PWD/.hf/hub
export DOCLING_DEVICE=auto          # 共用机器可用 CUDA_VISIBLE_DEVICES 指定卡

python eval/smoke_test.py            # 解析器冒烟
python eval/run_rag_eval.py --validate-only
```

预期：`docling 可用 = True`、`torch ... CUDA True`、`解析器：docling`。

## 正式入库 / 索引 / 服务

```bash
# 正式数据集（读 data/*.pdf，写 data/paper_cache）
python -m utils.read_utils --dir data --cache data/paper_cache --prefer auto

# RAG 索引
python -m rag.build_index

# 检索 / 答案
python -m rag.query "多智能体系统有哪些安全防护技术？" --top-k 5
RAG_LLM_BACKEND=local RAG_LLM_MODEL_PATH=/abs/path/to/Qwen3-8B \
python -m rag.answer "多智能体系统有哪些安全防护技术？"

# 后端 API
uvicorn server.main:app --host 127.0.0.1 --port 8000
```

## 注意

- `deploy/run.sh` 目前调用 `eval/run_eval.py`（**解析质量评测**，产物在 `eval/work`）；
  正式数据集请用上面的 `python -m utils.read_utils`。
- `eval/collect_results.py` 是旧版“打包回传”流程，只对解析评测有用，不是 RAG 正式数据。
- PDF 不入包：把 `data/*.pdf` 上传到节点即可；sidecar `*.meta.json` 一起上传。
- CPU 上约 8 秒/页；GPU（T4/A10 级别）预计 0.3–1 秒/页。
- 环境开关：`DOCLING_DEVICE=auto|cpu|cuda`、`DOCLING_OCR=1|0`、`DOCLING_TABLE=1|0`。
