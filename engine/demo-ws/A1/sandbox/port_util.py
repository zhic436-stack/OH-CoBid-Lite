"""待审工件：从配置字典里取出服务监听端口。"""

DEFAULT_PORT = 8080


def get_port(config):
    port = config.get("port")
    if port is None:
        return DEFAULT_PORT

    port = int(port)
    if not 0 <= port <= 65535:
        raise ValueError("port must be between 0 and 65535")

    return port
