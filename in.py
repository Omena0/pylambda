import socket
import threading

def handle(client):
    with client:
        request = client.recv(4096).decode()
        path = request.split(" ")[1] if request else "/"
        body = f"Hello from {path}!".encode()
        client.sendall(
            b"HTTP/1.1 200 OK\r\n"
            b"Content-Type: text/plain; charset=utf-8\r\n"
            + f"Content-Length: {len(body)}\r\n".encode()
            + b"Connection: close\r\n\r\n"
            + body
        )

server = socket.socket()
server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
server.bind(("0.0.0.0", 8080))
server.listen()

print("Listening on http://localhost:8080")

try:
    while True:
        client, address = server.accept()
        threading.Thread(target=handle, args=(client,), daemon=True).start()
except KeyboardInterrupt:
    print('Exiting')
