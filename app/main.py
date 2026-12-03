import argparse
import os
import sys
import threading
import time
import webbrowser

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from qpzt import bootstrap, config, logger, server
from qpzt.api import build as build_router
from qpzt.schedule import runner as scheduler
from qpzt.service import auth


def parse_args():
    parser = argparse.ArgumentParser(description=config.APP_NAME)
    parser.add_argument("--port", type=int, default=config.DEFAULT_PORT, help="服务端口")
    parser.add_argument("--host", default=config.HOST, help="监听地址")
    parser.add_argument("--no-browser", action="store_true", help="启动后不打开浏览器")
    parser.add_argument("--no-scheduler", action="store_true", help="不启动定时调度")
    parser.add_argument("--window", action="store_true", help="尝试以独立窗口打开")
    parser.add_argument("--reset-data", action="store_true", help="删除本地数据库并重新生成示例数据")
    return parser.parse_args()


def open_window(url, use_window=False):
    if use_window:
        try:
            import webview

            webview.create_window(config.APP_NAME, url, width=1440, height=900, min_size=(1180, 720))
            webview.start()
            return True
        except Exception as exc:
            logger.warn("独立窗口不可用，改用默认浏览器：%s" % exc)
    webbrowser.open(url)
    return False


def main():
    args = parse_args()
    summary = bootstrap.boot(reset=args.reset_data)
    config.HOST = args.host
    router = build_router()
    httpd = server.create(router, auth.resolve, port=args.port)
    port = httpd.server_address[1]
    url = "http://%s:%d/" % (args.host, port)
    if not args.no_scheduler:
        scheduler.start()
    logging_thread = threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.4}, daemon=True)
    logging_thread.start()
    logger.info("%s 已启动 %s" % (config.APP_NAME, url))
    print("=" * 62)
    print("%s %s" % (config.APP_NAME, config.APP_VERSION))
    print("访问地址：%s" % url)
    print("初始账号：admin / admin123")
    print("数据目录：%s" % config.DATA_DIR)
    print("=" * 62)
    if summary.get("seed", {}).get("seeded"):
        print("已生成示例数据：4 个数据集、4 张看板")
    if not args.no_browser:
        threading.Timer(1.0, lambda: open_window(url, args.window)).start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n正在关闭服务...")
    finally:
        scheduler.stop()
        httpd.shutdown()
        httpd.server_close()
        logger.info("服务已停止")
    return 0


if __name__ == "__main__":
    sys.exit(main())
