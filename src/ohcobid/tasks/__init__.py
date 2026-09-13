"""任务层：可自动验证的任务模板、数据集构建与 validator 注册表。"""

from .generators import CATEGORIES, GENERATORS
from .registry import DEFAULT_SEED, build_dataset, load_dataset, save_dataset
from .schemas import TaskSpec
from .validators import get_validator, register, registered_names, run_validator

__all__ = [
    "CATEGORIES",
    "GENERATORS",
    "DEFAULT_SEED",
    "build_dataset",
    "load_dataset",
    "save_dataset",
    "TaskSpec",
    "get_validator",
    "register",
    "registered_names",
    "run_validator",
]
