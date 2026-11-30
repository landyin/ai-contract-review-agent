"""配置管理。

设计原则：
1. 零依赖也能跑 —— 优先读取进程环境变量；若装了 python-dotenv 则额外加载 .env。
2. 没有 API Key 时自动进入 mock 模式，保证任何人 clone 下来都能演示全流程。
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass
class LLMConfig:
    """LLM 调用参数。"""
    api_key: str = ""
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4o-mini"
    temperature: float = 0.2  # 合同抽取要稳定，temperature 越低越可复现

    @property
    def mock_mode(self) -> bool:
        """未配置 API Key 时自动降级为 mock 模式。"""
        return not self.api_key.strip()


def load_config() -> LLMConfig:
    """从 .env / 环境变量加载配置。"""
    env_file = PROJECT_ROOT / ".env"
    if env_file.exists():
        try:
            from dotenv import load_dotenv  # 可选依赖，没装就跳过
            load_dotenv(env_file)
        except ImportError:
            _load_dotenv_manually(env_file)

    return LLMConfig(
        api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip(),
        model=os.getenv("LLM_MODEL", "gpt-4o-mini").strip(),
        temperature=float(os.getenv("LLM_TEMPERATURE", "0.2")),
    )


def _load_dotenv_manually(path: Path) -> None:
    """极简 .env 解析器，仅处理 KEY=VALUE，避免强制安装 python-dotenv。"""
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
