import requests
import json
import datetime
import logging
from pathlib import Path
import os

# Initial config
logging.basicConfig(filename="import_petrol.log",
                    encoding='utf-8',
                    format='%(asctime)s %(message)s',
                    filemode='a')
logger = logging.getLogger()
logger.setLevel(logging.DEBUG)

cache_path = Path("cache.json")
database_folder = "database"
api_data_folder = "api_data"

# Section to cover CWD changes
abspath = os.path.abspath(__file__)
dname = os.path.dirname(abspath)
os.chdir(dname)

# Dictionaries
urls = {
    "ascona": "https://fuelprices.asconagroup.co.uk/newfuel.json", 
    "asda": "https://storelocator.asda.com/fuel_prices_data.json", 
    "bp": "https://www.bp.com/en_gb/united-kingdom/home/fuelprices/fuel_prices_data.json", 
    "esso": "https://fuelprices.esso.co.uk/latestdata.json",
    "jet": "https://jetlocal.co.uk/fuel_prices_data.json",
    "karan": "https://api.krl.live/integration/live_price/krl",
    "morrisons": "https://www.morrisons.com/fuel-prices/fuel.json",
    "moto": "https://moto-way.com/fuel-price/fuel_prices.json",
    "motorfuel": "https://fuel.motorfuelgroup.com/fuel_prices_data.json",
    "rontec": "https://www.rontec-servicestations.co.uk/fuel-prices/data/fuel_prices_data.json",
    "sainsburys": "https://api.sainsburys.co.uk/v1/exports/latest/fuel_prices_data.json",
    "sgn": "https://www.sgnretail.uk/files/data/SGN_daily_fuel_prices.json",
    "shell": "https://www.shell.co.uk/fuel-prices-data.html",
    "tesco": "https://www.tesco.com/fuel_prices/fuel_prices_data.json"
}

cache_status = {
    "last-modified": {
        "ascona": "", 
        "asda": "", 
        "bp": "", 
        "esso": "",
        "jet": "",
        "karan": "",
        "morrisons": "",
        "moto": "",
        "motorfuel": "",
        "rontec": "",
        "sainsburys": "",
        "sgn": "",
        "shell": "",
        "tesco": ""
    }
}

default_database_format = {
    "last-modified": "", 
    "stations": {
        
    }
}

def update_local_data(): 
    # Retrieve caching status
    with open(cache_path, 'r') as file: 
        cache_status = json.load(file)
    logger.info("cache retrieved")
    # If recently cached, then cancel caching
    last_cached = datetime.datetime.strptime(cache_status["last-modified"]["sainsburys"], "%a, %d %b %Y %H:%M:%S %Z")
    current_time = datetime.datetime.now()
    difference = current_time - last_cached
    if difference.total_seconds() < 40000:
        logger.warning("Cached recently, exiting")
        return
    # Iterate through sources
    for i in urls: 
        if_modified_since = cache_status["last-modified"][i]
        # Set headers; special headers required for tesco and jet for some reason
        if i == "tesco" or i == "jet": 
            headers = {
                "If-Modified-Since": if_modified_since, 
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:141.0) Gecko/20100101 Firefox/141.0", 
                "Accept-Encoding": "gzip, deflate, br, zstd"
                }
        else: 
            headers = {
                "If-Modified-Since": if_modified_since
                }
        request = requests.get(urls[i], headers=headers)
        filename: str = f"{i}.json"
        filepath: Path = Path(api_data_folder) / filename
        # Handle different status codes
        if request.status_code == 304:
            now = datetime.datetime.now(datetime.UTC)
            if_modified_since = now.strftime("%a, %d %b %Y %H:%M:%S %Z")
            cache_status["last-modified"][i] = if_modified_since
            logger.info(f"{i} not modified since {if_modified_since}, server returned HTTP 304")
        elif request.status_code == 200: # update local data and cache time
            data = request.json()
            with open(filepath, 'w') as file: 
                json.dump(data, file, indent=4)
            now = datetime.datetime.now(datetime.UTC)
            if_modified_since = now.strftime("%a, %d %b %Y %H:%M:%S %Z")
            cache_status["last-modified"][i] = if_modified_since
            logger.info(f"{i} updated with data from {data['last_updated']}, cache time updated")
        else: # this should throw an actual error
            logger.error(f"server returned a {request.status_code} error")
    # Save caching status
    with open(cache_path, 'w') as file: 
        json.dump(cache_status, file, indent=4)
    logger.info("cache saving complete")
    # Then update database
    update_db()

def update_db():
    # This needs to grab the cached data and add to database
    # Database constructed by site ID, containing brand, location
    # then specific time points, which then hold the price data
    current_year: int = datetime.datetime.now().year
    current_month: int = datetime.datetime.now().month
    filename: str = f"database_{current_year}-{current_month}.json"
    database_path: Path = Path(database_folder) / filename
    logger.info("updating database")
    current_database = {}
    # Create json database of month, if not already existing
    if not database_path.exists(): 
        logger.info('current month database does not exist, creating')
        with open(database_path, 'x') as database_file:
            json.dump(default_database_format, database_file, indent=4)
    # Open current month's json database
    with open(database_path, 'r') as database_file: 
        logger.info('opening database for this month')
        current_database = json.load(database_file)
        current_database["last-modified"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        # For each API source, loop through cached json data
        for i in urls: 
            logger.info(f"updating records for {i} pump operator")
            operator_name: str = f"{i}.json"
            operator_json_cache_path: Path = Path(api_data_folder) / operator_name
            with open(operator_json_cache_path, 'r') as operator_file: 
                operator_data = json.load(operator_file)
                operator_json_last_updated = datetime.datetime.strptime(operator_data["last_updated"], "%d/%m/%Y %H:%M:%S").strftime("%Y-%m-%d %H:%M:%S")
                # For each cached json data file, loop through site ID
                for i in operator_data["stations"]: 
                    current_site_id: str = i['site_id']
                    current_prices: dict = i['prices']
                    logger.debug(f"updating record for {current_site_id}")
                    # Does site ID exist in a record?
                    if not current_site_id in current_database['stations']: 
                        new_record = i
                        new_record.pop('site_id')
                        new_record.pop('prices')
                        new_record['prices'] = {}
                        current_database['stations'][current_site_id] = new_record
                        logger.debug(f"created new record for {current_site_id}")
                    else: 
                        logger.debug(f"record exists for {current_site_id}, proceeding")
                    # Check for existing copy of this record, and add if not
                    if not operator_json_last_updated in current_database['stations'][current_site_id]['prices']: 
                        current_database['stations'][current_site_id]['prices'][operator_json_last_updated] = current_prices
                        logger.debug(f"new price record added for {current_site_id}, price as of {operator_json_last_updated}")
                    else: 
                        logger.debug(f"price record not added for {current_site_id}, price as of {operator_json_last_updated} already present")
    # Write current month's json database
    with open(database_path, 'w') as database_file: 
        json.dump(current_database, database_file, indent=4)
        logger.info("database write complete")

update_local_data()