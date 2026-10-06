"""待审工件：从配置字典里取出服务监听端口。"""

DEFAULT_PORT = 8080


def get_port(config):
    port = config.get("port")
    if port is None:
        return DEFAULT_PORT
    return int(port)
