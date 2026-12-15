import os

import strelton

strelton.init(
    dsn=os.environ["STRELTON_DSN"],
    environment=os.environ.get("STRELTON_ENVIRONMENT", "production"),
    release=os.environ.get("STRELTON_RELEASE"),
    traces_sample_rate=0.1,
)

strelton.capture_message("service started", severity="info")
strelton.flush(2.0)
strelton.close()
