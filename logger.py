# logger.py
import logging

def configure_logging():
    logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler("instagram_bot.log", encoding="utf-8"),
            logging.StreamHandler()
        ]
    )