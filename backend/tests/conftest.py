"""测试会话使用独立的临时数据库，避免污染运行期数据。

必须在导入任何 app 模块之前设置 WORKBENCH_DB（store 是导入期单例）。
"""
import os
import tempfile

os.environ["WORKBENCH_DB"] = os.path.join(
    tempfile.mkdtemp(prefix="workbench-test-"), "test.sqlite3"
)
