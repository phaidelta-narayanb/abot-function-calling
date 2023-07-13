import requests



fulfillment_url = "http://localhost:8001"



def get_api_response(url, params):
    try:
        url = fulfillment_url+url
        response = requests.get(url=url,params=params)
        if response.status_code == 200:
            data = response.json()
            return data
        else:
            return f"Request failed with status code: {response.status_code}"
        
    except requests.exceptions.RequestException as e:
        return f"Error: {e}"


