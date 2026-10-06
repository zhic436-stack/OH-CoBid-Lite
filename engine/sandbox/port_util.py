"""待审工件：从配置字典里取出服务监听端口。"""

DEFAULT_PORT = 8080


def get_port(config):
    return int(config.get("port") or DEFAULT_PORT)
