# Petrol Pricing application
## Description
This is a petrol price indexing webapp, designed to pull data from the [UK open APIs](https://www.gov.uk/guidance/access-fuel-price-data) daily, cache these, and return relevant data when queried. 

A Streamlit interface is used to provide distance, ETA, petrol station details, and prices for petrol per litre, per given refueling volume, for a return trip, total cost, as well as a price history. This also displays a map using Streamlit Folium with nearby stations coded as per the indices in the table. 

## Example docker-compose.yml
```
version: "3"
services:
  app:
    image: petrol-pricing:latest
    ports: 
      - 8501:8501
    volumes:
      - /var/lib/docker/volumes/petrol-pricing/_data/app:/app
```

## Notes
This project uses a modified local version of the python `pgeocode` library, as `pgeocode` will currently strip the inward code before querying, giving vague longitude and latitude results. This is due to its lack of support for the underlying full GB dataset from GeoNames. I have patched the full GB dataset in manually and adjusted it to the correct format in order to easily obtain latitude and longitude from a full UK postcode. 

This has some knock-on effects; the environment variable PGEOCODE_DATA_DIR is set in Docker to point to the directory containing the cached GB geocode file and a local copy of the `pgeocode` library is used. 

Caveat emptor: code is messy and I haven't been completely consistent in how I use `uv` and `pip` venvs, so there may be some debugging to do if you intend to host this yourself. 

### ORS
This also relies on a copy of `openrouteservice` running at port `8010` locally at address `192.168.1.17`, modifiable by changing `ors_endpoint_address` in `filter_stations.py`. 

Details can be found at the [openrouteservice GitHub pages link](https://giscience.github.io/openrouteservice/run-instance/running-with-docker), of note you will have to customise the memory to be sufficient for building the route cache (and sufficiently low not to cause out of memory errors), as well as changing the ors-config.yml to point to your source file and increasing your `ors.endpoints.matrix.maximum_routes` to 6000. 

