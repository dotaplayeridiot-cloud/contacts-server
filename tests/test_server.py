"""Проверки страниц и HTTP-сервера: GET, POST, ошибки и чтение файлов."""

import socket
import threading
from collections.abc import Iterator
from http.server import HTTPServer
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

import server


@pytest.fixture
def running_server() -> Iterator[str]:
    """Запустить сервер на свободном порту в отдельном потоке."""
    httpd = server.create_server(port=0)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    host, port = httpd.server_address[:2]
    yield f"http://{host}:{port}"
    httpd.shutdown()
    httpd.server_close()
    thread.join(timeout=5)


def get(url: str) -> tuple[int, str, bytes]:
    """Выполнить GET-запрос и вернуть статус, Content-Type и тело."""
    return get_request(Request(url))


def get_request(request: Request) -> tuple[int, str, bytes]:
    """Выполнить запрос и вернуть статус, Content-Type и тело (в том числе для ошибок)."""
    try:
        with urlopen(request, timeout=10) as response:
            return response.status, response.headers["Content-Type"], response.read()
    except HTTPError as error:
        return error.code, error.headers["Content-Type"], error.read()


def test_read_page() -> None:
    """Страница читается из папки templates."""
    content = server.read_page("contacts.html")

    assert "<!DOCTYPE html>" in content
    assert "Контакты" in content


def test_read_page_missing_file() -> None:
    """Отсутствующий шаблон вызывает FileNotFoundError."""
    with pytest.raises(FileNotFoundError):
        server.read_page("missing.html")


@pytest.mark.parametrize("page", ["contacts.html", "404.html", "500.html"])
def test_pages_have_structure(page: str) -> None:
    """В каждой странице есть хедер, боди, футер и подключён Bootstrap."""
    content = server.read_page(page)

    assert "<header" in content
    assert "<main" in content
    assert "<footer" in content
    assert "bootstrap" in content
    assert "cdn.jsdelivr.net" in content


def test_get_root_returns_contacts(running_server: str) -> None:
    """GET / отдаёт страницу контактов с Content-Type text/html."""
    status, content_type, body = get(running_server + "/")

    assert status == 200
    assert content_type == "text/html; charset=utf-8"
    assert "Контакты".encode() in body
    assert b"<footer" in body


def test_get_any_path_returns_contacts(running_server: str) -> None:
    """Любой GET-запрос возвращает страницу контактов."""
    status, content_type, body = get(running_server + "/any/unknown/page")

    assert status == 200
    assert content_type.startswith("text/html")
    assert "Контакты".encode() in body


def test_get_404_page(running_server: str) -> None:
    """Демонстрационная страница 404 отдаётся со статусом 404."""
    status, _, body = get(running_server + "/404")

    assert status == 404
    assert "Страница не найдена".encode() in body


def test_get_500_page(running_server: str) -> None:
    """Демонстрационная страница 500 отдаётся со статусом 500."""
    status, _, body = get(running_server + "/500")

    assert status == 500
    assert "Внутренняя ошибка сервера".encode() in body


def test_post_form(running_server: str, capsys: pytest.CaptureFixture[str]) -> None:
    """POST с данными формы печатает их в консоль и возвращает страницу."""
    payload = "name=Иван&email=ivan%40example.com&message=Привет"
    request = Request(
        running_server + "/",
        data=payload.encode("utf-8"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )

    with urlopen(request, timeout=10) as response:
        body = response.read()

    output = capsys.readouterr().out
    assert response.status == 200
    assert "Контакты".encode() in body
    assert "Получены данные POST-запроса" in output
    assert "name: Иван" in output
    assert "email: ivan@example.com" in output


def test_post_empty_body(running_server: str, capsys: pytest.CaptureFixture[str]) -> None:
    """Пустой POST не ломает сервер и отмечается в консоли."""
    request = Request(running_server + "/", data=b"", method="POST")

    with urlopen(request, timeout=10) as response:
        assert response.status == 200

    assert "(пустое тело запроса)" in capsys.readouterr().out


def test_get_page_read_error(
    running_server: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ошибка чтения шаблона при GET отдаёт 500 без падения сервера."""
    def broken_read(page_name: str) -> str:
        raise OSError("файл недоступен")

    monkeypatch.setattr(server, "read_page", broken_read)

    status, _, body = get(running_server + "/")

    assert status == 500
    assert "Внутренняя ошибка сервера".encode() in body


def test_post_page_read_error(
    running_server: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ошибка чтения шаблона при POST отдаёт 500 без падения сервера."""
    def broken_read(page_name: str) -> str:
        raise OSError("файл недоступен")

    monkeypatch.setattr(server, "read_page", broken_read)
    request = Request(running_server + "/", data=b"name=test", method="POST")

    status, _, body = get_request(request)
    assert status == 500
    assert "Внутренняя ошибка сервера".encode() in body


def test_post_invalid_content_length(
    running_server: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Некорректный Content-Length не роняет сервер: тело считается пустым."""
    host, port = running_server.removeprefix("http://").split(":")
    with socket.create_connection((host, int(port)), timeout=10) as connection:
        connection.sendall(
            b"POST / HTTP/1.1\r\nHost: test\r\nContent-Length: abc\r\n\r\n"
        )
        response = connection.recv(4096)

    assert b"200" in response.split(b"\r\n", 1)[0]
    assert "(пустое тело запроса)" in capsys.readouterr().out


def test_create_server() -> None:
    """create_server отдаёт готовый HTTPServer."""
    httpd = server.create_server(port=0)
    try:
        assert isinstance(httpd, HTTPServer)
    finally:
        httpd.server_close()


def test_main_starts_and_stops(monkeypatch: pytest.MonkeyPatch) -> None:
    """main запускает сервер и корректно завершается по Ctrl+C."""
    calls: dict[str, bool] = {"closed": False}

    class FakeServer:
        def serve_forever(self) -> None:
            raise KeyboardInterrupt

        def server_close(self) -> None:
            calls["closed"] = True

    def fake_create(host: str = server.HOST, port: int = server.PORT) -> Any:
        return FakeServer()

    monkeypatch.setattr(server, "create_server", fake_create)

    server.main()

    assert calls["closed"] is True
