import api_request


def genesis_warehouse_summary(warehouse_id: int):
    return api_request.get_genesis_response(api=f"/locations/{warehouse_id}/summary")


def genesis_warehouse_units_and_sensors(warehouse_id: int):
    api_request.get_genesis_response(api=f"/metrics/warehouse/{warehouse_id}")


def genesis_sensor_data_history(
    sensor_id: int, start_time: str, end_time: str, interval: str
):
    para = {
        "start_time": start_time,
        "end_time": end_time,
        "interval": interval,
    }
    return api_request.get_genesis_response(
        api=f"/api/history/{sensor_id}", params=para
    )
