import requests
from requests import Response
from edopro_hd_downloader.card_identity import is_rush_id, is_rush_record, is_ignored_id, remember_api_cards
from edopro_hd_downloader.constants import YGOPRODECK_CARDS_URL
from edopro_hd_downloader.web_access.request_helper import DownloadPaused, make_request


def _get_ids_from_response(response: Response) -> list[int]:
	"""Returns only the ids of the cards requested"""
	data = response.json()["data"]
	remember_api_cards(data)
	ids: list[int] = list()

	for card in data:
		if not is_rush_record(card):
			ids.extend(img["id"] for img in card["card_images"] if not (is_rush_id(img["id"]) or is_ignored_id(img["id"])))
	return ids

def get_all_cards() -> list[int]:
	"""Returns the ids of all Yu-Gi-Oh! cards in `db.ygoprodeck.com` database"""

	try:
		response = make_request(YGOPRODECK_CARDS_URL, params={"misc": "yes"})
		return _get_ids_from_response(response)
	except DownloadPaused:
		raise
	except Exception as e:
		print(f"Error fetching db.ygoprodeck.com: {type(e).__name__}\n{e}")

	return list()

def get_all_cards_and_fields():
    try:
        response = make_request(YGOPRODECK_CARDS_URL, params={"misc": "yes"})
        data = response.json()["data"]
        remember_api_cards(data)
        cards, fields = [], []
        for record in data:
            if is_rush_record(record):
                continue
            ids = [image["id"] for image in record["card_images"]
                   if not (is_rush_id(image["id"]) or is_ignored_id(image["id"]))]
            cards.extend(ids)
            if record.get("type") == "Spell Card" and record.get("race") == "Field":
                fields.extend(ids)
        return cards, fields
    except DownloadPaused:
        raise
    except (ValueError, KeyError, requests.RequestException) as error:
        print(f"Error fetching db.ygoprodeck.com: {error}")
        return [], []



def get_all_fields() -> list[int]:
	"""
	Returns the ids of all Yu-Gi-Oh! Field Spell cards in
	`db.ygoprodeck.com` database
	"""

	try:
		response = make_request(
			YGOPRODECK_CARDS_URL,
			params={"type": "spell card", "race": "field", "misc": "yes"}
		)
		return _get_ids_from_response(response)
	except DownloadPaused:
		raise
	except Exception as e:
		print(f"Error fetching db.ygoprodeck.com: {type(e).__name__}\n{e}")

	return list()

def get_all_tokens() -> list[int]:
	"""
	Return the ids of all Tokens in the `db.ygoprodeck.com` database
	"""

	try:
		response = make_request(
			YGOPRODECK_CARDS_URL,
			params={"type": "token", "misc": "yes"}
		)
		return _get_ids_from_response(response)
	except DownloadPaused:
		raise
	except Exception as e:
		print(f"Error fetching db.ygoprodeck.com: {type(e).__name__}\n{e}")

	return list()
