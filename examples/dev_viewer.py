
import strelton

strelton.init(
    dsn="http://bra_test_" + "f" * 24 + "@127.0.0.1:8000/1",
    environment="local",
)
strelton.capture_message("hello from the playground")
strelton.flush(2.0)
