"""Entry point for the Google Marketplace Handler."""

import logging
import os

import uvicorn


def main() -> None:
    """Run the Marketplace Handler with Uvicorn."""
    log_level = os.getenv("LOG_LEVEL", "INFO").upper()
    logging.basicConfig(level=log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    uvicorn.run(
        "google_documentation_agent.marketplace.app:create_app",
        host=os.getenv("HANDLER_HOST", "0.0.0.0"),
        port=int(os.getenv("HANDLER_PORT", "8081")),
        factory=True,
        log_level=log_level.lower(),
    )


if __name__ == "__main__":
    main()
