"""Простой веб-сервер без фреймворков: страница «Контакты» и обработка POST."""

import logging
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"
HOST = "127.0.0.1"
PORT = 8000
HTML_CONTENT_TYPE = "text/html; charset=utf-8"

logger = logging.getLogger(__name__)


def read_page(page_name: str) -> str:
    """Прочитать HTML-страницу из папки templates через контекстный менеджер."""
    page_path = TEMPLATES_DIR / page_name
    with open(page_path, encoding="utf-8") as page_file:
        return page_file.read()


class ContactsHandler(BaseHTTPRequestHandler):
    """Обработчик запросов: на GET возвращает HTML, на POST печатает данные."""

    server_version = "ContactsServer/1.0"

    def _send_html(self, content: str, status: int = 200) -> None:
        """Отправить HTML-страницу с корректными заголовками."""
        payload = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", HTML_CONTENT_TYPE)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:
        """Вернуть страницу «Контакты» на любой GET-запрос.

        Дополнительно реализованы демонстрационные страницы ошибок:
        ``/404`` и ``/500`` возвращают соответствующие статусы и шаблоны.
        """
        try:
            if self.path.startswith("/404"):
                self._send_html(read_page("404.html"), status=404)
            elif self.path.startswith("/500"):
                self._send_html(read_page("500.html"), status=500)
            else:
                self._send_html(read_page("contacts.html"))
        except OSError:
            logger.exception("Не удалось прочитать HTML-страницу")
            self._send_html("<h1>Внутренняя ошибка сервера</h1>", status=500)

    def do_POST(self) -> None:
        """Принять данные формы, вывести их в консоль и показать страницу."""
        try:
            length = int(self.headers.get("Content-Length", 0))
        except (TypeError, ValueError):
            length = 0

        raw_body = self.rfile.read(length).decode("utf-8", errors="replace") if length else ""
        form_data: dict[str, list[str]] = parse_qs(raw_body)
        print("Получены данные POST-запроса:")
        for field, values in form_data.items():
            print(f"  {field}: {', '.join(values)}")
        if not form_data:
            print("  (пустое тело запроса)")

        try:
            self._send_html(read_page("contacts.html"))
        except OSError:
            logger.exception("Не удалось прочитать HTML-страницу")
            self._send_html("<h1>Внутренняя ошибка сервера</h1>", status=500)

    def log_message(self, format: str, *args: Any) -> None:
        """Писать лог запросов в стандартный поток ошибок."""
        logger.info("%s - %s", self.address_string(), format % args)


def create_server(host: str = HOST, port: int = PORT) -> HTTPServer:
    """Создать HTTP-сервер с обработчиком страницы контактов."""
    return HTTPServer((host, port), ContactsHandler)


def main() -> None:
    """Запустить сервер и ждать запросы."""
    logging.basicConfig(level=logging.INFO)
    server = create_server()
    print(f"Сервер запущен: http://{HOST}:{PORT}")
    print("Для остановки нажмите Ctrl+C")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nСервер остановлен")
    finally:
        server.server_close()


if __name__ == "__main__":  # pragma: no cover
    main()
