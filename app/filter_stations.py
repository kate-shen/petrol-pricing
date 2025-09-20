import json
import datetime
import logging
import re
import geopy.distance
import requests
from pathlib import Path
from math import isnan
import pgeocode

logging.basicConfig(filename="filter_stations.log",
                    format='%(asctime)s %(message)s',
                    filemode='w')
logger = logging.getLogger()
logger.setLevel(logging.DEBUG)

database_folder: str = "database"
postcode_database: dict = {}
closest_stations: dict = {}
ors_endpoint_address: str = "http://192.168.1.17:8010/ors/v2/matrix/driving-car"

dist = pgeocode.GeoDistance(country = "GB")
nomi = pgeocode.Nominatim('GB')

def filter_stations(postcode: str = "EH8 9YL", distance_limit: int = 20): 
    # Check postcode is in a valid format
    pattern = re.compile("^([A-Za-z][A-Ha-hJ-Yj-y]?[0-9][A-Za-z0-9]? ?[0-9][A-Za-z]{2}|[Gg][Ii][Rr] ?0[Aa]{2})$")
    if bool(pattern.match(postcode)) is False:
        logging.error('Postcode provided does not follow a UK postcode regex, exiting')
        return
    # Setting up
    current_year: int = datetime.datetime.now().year
    current_month: int = datetime.datetime.now().month
    # Setting up prices/postcode database paths
    prices_filename: str = f"database_{current_year}-{current_month}.json"
    prices_database_path: Path = Path(database_folder) / prices_filename
    postcode_database_filename: str = 'postcodes.json'
    postcode_database_path: Path = Path(database_folder) / postcode_database_filename
    ## Open prices database
    with open(prices_database_path, 'r') as prices_database_file: 
        logger.info('opening database for this month')
        current_prices_database = json.load(prices_database_file)
        # Open postcode database
        with open(postcode_database_path, 'r') as postcode_database_file: 
            logger.info('opening postcode_database')
            postcode_database = json.load(postcode_database_file)
            # Check if current postcode entry exists
            if postcode in postcode_database['distances_by_postcode']:
                logger.info('records for this postcode found, returning closest stations')
                closest_stations = {round(float(key), 3): value for key, value in postcode_database['distances_by_postcode'][postcode].items() if float(key) < float(distance_limit)}
                for i in closest_stations: 
                    site_id: str = closest_stations[i]
                    site_data: dict = current_prices_database['stations'][site_id]
                    try: 
                        site_data['E10 price'] = list(site_data['prices'].values())[-1]['E10']
                    except: 
                        site_data['E10 price'] = None
                    site_data['road distance'] = postcode_database['road_data'][postcode][site_id][0]
                    site_data['road duration'] = postcode_database['road_data'][postcode][site_id][1]
                    closest_stations[i] = site_data
                return closest_stations
            else: 
                # If no postcode entry exists, create new record
                logger.info('no record for this postcode found, opening postcode_database (writing)')
                postcode_database['distances_by_postcode'][postcode] = {}
                postcode_database['road_data'][postcode] = {}
                petrol_station_id_array = []
                postcode_array = []
                # Query straight-line distances between postcode and petrol station postcodes
                for i in current_prices_database['stations']:
                    petrol_station_id_array.append(i)
                    postcode_array.append(current_prices_database['stations'][i]['postcode'])
                logger.info(f"petrol station postcode array compiled: {postcode_array}")
                given_postcode_array = [postcode] * len(postcode_array) # Construct array using supplied postcode
                postcode_distances = dist.query_postal_code(given_postcode_array, postcode_array)
                logger.info(f"postcode distances are {postcode_distances}")
                # Query road distances
                ## Find location of postcode
                site_longlats = []
                postcode_query = nomi.query_postal_code(postcode)
                postcode_longlat = [float(postcode_query['longitude']), float(postcode_query['latitude'])]
                site_longlats.append(postcode_longlat)
                ## Append longlats of sites
                for site in current_prices_database['stations']: 
                    site_postcode = current_prices_database['stations'][site]['postcode']
                    site_longitude = current_prices_database['stations'][site]['location']['longitude']
                    site_latitude = current_prices_database['stations'][site]['location']['latitude']
                    if site_longitude == 0.0: 
                        site_longlats.append(postcode_longlat) # To be discarded
                    elif site_postcode.startswith('GX') == True: 
                        site_longlats.append(postcode_longlat) # To be discarded
                    else: 
                        site_longlats.append([site_longitude, site_latitude])
                ## Construct query
                payload = {
                    "locations": site_longlats,
                    "metrics": ["distance", "duration"],
                    "sources": [0]
                }
                headers = {
                    'Accept': 'application/json, application/geo+json, application/gpx+xml, img/png; charset=utf-8',
                    'Content-Type': 'application/json; charset=utf-8'
                }
                ## Send query
                road_distance_query = requests.post(ors_endpoint_address, headers=headers, json=payload)
                ## Pull appropriate data
                road_distance_query_results = road_distance_query.json()
                road_distance_durations = road_distance_query_results['durations'][0]
                road_distance_distances = road_distance_query_results['distances'][0]
                ## Remove inappropriate data
                road_distance_durations.pop(0) # Remove first item, which is source to source
                road_distance_distances.pop(0) # Remove first item, which is source to source
                indices_invalid = [index for (index, item) in enumerate(road_distance_durations) if item == 0.0]
                for item in indices_invalid: 
                    road_distance_durations[item] = None
                    road_distance_distances[item] = None
                road_iteration_index = 0
                for station_id in petrol_station_id_array: 
                    postcode_database['road_data'][postcode][station_id] = [road_distance_distances[road_iteration_index], road_distance_durations[road_iteration_index]]
                    road_iteration_index += 1
                # Add distances and station IDs to postcode database
                for key, value in zip(postcode_distances, petrol_station_id_array): 
                    if isnan(key) is False: 
                        postcode_database['distances_by_postcode'][postcode][key] = value
                logger.info(f"postcode distance cache complete: {postcode_database['distances_by_postcode'][postcode]}")
                # Order data by distance (key) rather than original order (import order from API)
                postcode_database['distances_by_postcode'][postcode] = dict(sorted(postcode_database['distances_by_postcode'][postcode].items()))
                logger.info(f"postcode distance cache sorted by distance")
        # Write to postcode database
        # This will only be triggered if no current postcode entry exists, otherwise it returns early
        with open(postcode_database_path, 'w') as postcode_database_file: 
            json.dump(postcode_database, postcode_database_file, indent=4)
            logger.info("postcode database written")
        # Return desired data
        closest_stations = {round(float(key), 3): value for key, value in postcode_database['distances_by_postcode'][postcode].items() if float(key) < float(distance_limit)}
        for i in closest_stations: 
            site_id: str = closest_stations[i]
            site_data: dict = current_prices_database['stations'][site_id]
            try: 
                site_data['E10 price'] = list(site_data['prices'].values())[-1]['E10']
            except: 
                site_data['E10 price'] = None
            site_data['road distance'] = postcode_database['road_data'][postcode][site_id][0]
            site_data['road duration'] = postcode_database['road_data'][postcode][site_id][1]
            closest_stations[i] = site_data
        return closest_stations

#filter_stations("EH8 9YL", 20)
