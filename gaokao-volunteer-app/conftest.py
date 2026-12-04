"""离线 pytest 全局配置。

设计目标：在任何无外网、无图形显示器的环境（CI / 沙箱 / 普通开发机）
都能稳定跑通，不依赖网络请求、不启动真实 Tk 主循环。

- 默认禁止真实网络 socket，未 mock 的网络调用会立即抛 OSError（快速失败，
  而非挂起等待超时）。
- 带 @pytest.mark.network / @pytest.mark.gui 的用例自动跳过。
- tests/ 内既有的 GUI 测试已用 mock 替换 customtkinter.CTk，无需显示器。
"""
import pytest
import socket


@pytest.fixture(autouse=True)
def _offline_block_network():
    """离线环境默认禁用真实 socket，防止测试隐式依赖外网。"""
    real_socket = socket.socket

    def _blocked(*args, **kwargs):
        raise OSError("offline pytest: real network socket is disabled")

    socket.socket = _blocked
    try:
        yield
    finally:
        socket.socket = real_socket


def pytest_collection_modifyitems(config, items):
    """无外网 / 无显示器时，跳过标记为 network / gui 的用例。"""
    skip_network = pytest.mark.skip(reason="offline: 跳过需要外网的用例")
    skip_gui = pytest.mark.skip(reason="headless: 跳过需要图形显示器的用例")
    for item in items:
        if item.get_closest_marker("network"):
            item.add_marker(skip_network)
        if item.get_closest_marker("gui"):
            item.add_marker(skip_gui)
