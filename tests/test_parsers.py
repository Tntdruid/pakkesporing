"""Parsing of carrier responses into TrackingResult."""

from datetime import datetime

from api.bring import Bring
from api.gls import GLS
from api.models import ParcelStatus
from api.postnord import PostNord

POSTNORD_DELIVERED = {
    "TrackingInformationResponse": {
        "shipments": [
            {
                "shipmentId": "00370712345678901234",
                "status": "DELIVERED",
                "statusText": {"header": "Pakken er leveret", "body": "Leveret til modtager"},
                "deliveryDate": "2026-12-01T13:05:00",
                "consignor": {"name": "Zalando"},
                "items": [
                    {
                        "events": [
                            {
                                "eventTime": "2026-11-30T08:00:00",
                                "eventDescription": "Pakken er sorteret",
                                "location": {"displayName": "Taastrup"},
                            },
                            {
                                "eventTime": "2026-12-01T13:05:00",
                                "eventDescription": "Pakken er leveret",
                                "location": {"displayName": "Aarhus"},
                            },
                        ]
                    }
                ],
            }
        ]
    }
}


def test_postnord_delivered():
    result = PostNord(None, api_key="x").parse("00370712345678901234", POSTNORD_DELIVERED)
    assert result.status is ParcelStatus.DELIVERED
    assert result.sender == "Zalando"
    assert result.status_text == "Pakken er leveret"
    assert result.delivered_at == datetime.fromisoformat("2026-12-01T13:05:00+01:00")
    # newest first
    assert [e.location for e in result.events] == ["Aarhus", "Taastrup"]
    assert result.latest_event.description == "Pakken er leveret"


def test_postnord_en_route_out_for_delivery_from_event_text():
    data = {
        "TrackingInformationResponse": {
            "shipments": [
                {
                    "status": "EN_ROUTE",
                    "estimatedTimeOfArrival": "2026-12-04T16:00:00",
                    "items": [
                        {
                            "events": [
                                {"eventTime": "2026-12-04T07:10:00", "eventDescription": "Pakken er ude til levering"}
                            ]
                        }
                    ],
                }
            ]
        }
    }
    result = PostNord(None, api_key="x").parse("1", data)
    assert result.status is ParcelStatus.OUT_FOR_DELIVERY
    assert result.estimated_delivery.hour == 16


def test_postnord_available_for_delivery_is_pickup():
    data = {"TrackingInformationResponse": {"shipments": [{
        "status": "AVAILABLE_FOR_DELIVERY",
        "deliveryPoint": {"displayName": "Netto Banegårdsgade"},
    }]}}
    result = PostNord(None, api_key="x").parse("1", data)
    assert result.status is ParcelStatus.READY_FOR_PICKUP
    assert result.pickup_location == "Netto Banegårdsgade"


def test_postnord_not_found():
    for data in (None, {}, {"TrackingInformationResponse": {"shipments": []}}):
        assert PostNord(None, api_key="x").parse("1", data).status is ParcelStatus.NOT_FOUND


def test_postnord_unknown_status_falls_back_to_text():
    data = {"TrackingInformationResponse": {"shipments": [{
        "status": "OTHER", "statusText": {"header": "Pakken er returneret til afsender"},
    }]}}
    assert PostNord(None, api_key="x").parse("1", data).status is ParcelStatus.RETURNED


BRING_READY = {
    "apiVersion": "2",
    "consignmentSet": [
        {
            "consignmentId": "70438101234567890",
            "senderName": "Elkjøp",
            "packageSet": [
                {
                    "packageNumber": "370438101234567890",
                    "statusDescription": "Klar til afhentning",
                    "dateOfEstimatedDelivery": "2026-12-03",
                    "expectedPickupUnitName": "Coop 365 Vesterbro",
                    "eventSet": [
                        {
                            "description": "Sendingen er klar til afhentning",
                            "status": "READY_FOR_PICKUP",
                            "dateIso": "2026-12-03T10:00:00+01:00",
                            "city": "København V",
                            "postalCode": "1620",
                        },
                        {
                            "description": "Intern scanning",
                            "status": "IN_TRANSIT",
                            "insignificant": True,
                            "dateIso": "2026-12-03T11:00:00+01:00",
                        },
                        {
                            "description": "Sendingen er afsendt",
                            "status": "IN_TRANSIT",
                            "displayDate": "01.12.2026",
                            "displayTime": "18:30",
                        },
                    ],
                }
            ],
        }
    ],
}


def test_bring_ready_for_pickup_ignores_insignificant_events():
    result = Bring(None, api_uid="a", api_key="b").parse("370438101234567890", BRING_READY)
    assert result.status is ParcelStatus.READY_FOR_PICKUP
    assert result.pickup_location == "Coop 365 Vesterbro"
    assert result.sender == "Elkjøp"
    assert len(result.events) == 2
    assert result.events[0].location == "1620, København V"
    assert result.events[1].time == datetime.fromisoformat("2026-12-01T18:30:00+01:00")
    assert result.estimated_delivery.date().isoformat() == "2026-12-03"


def test_bring_error_and_empty_are_not_found():
    bring = Bring(None, api_uid="a", api_key="b")
    assert bring.parse("x", {"consignmentSet": [{"error": {"code": "404"}}]}).status is ParcelStatus.NOT_FOUND
    assert bring.parse("x", None).status is ParcelStatus.NOT_FOUND


def test_bring_returned_to_sender():
    data = {"consignmentSet": [{"packageSet": [{"eventSet": [
        {"description": "Returned", "status": "DELIVERED_SENDER", "dateIso": "2026-12-01T10:00:00+01:00"}
    ]}]}]}
    assert Bring(None, api_uid="a", api_key="b").parse("x", data).status is ParcelStatus.RETURNED


GLS_IN_DELIVERY = {
    "tuStatus": [
        {
            "tuNo": "12345678901",
            "progressBar": {"statusInfo": "INDELIVERY", "statusText": "Pakken er ude til levering"},
            "history": [
                {"date": "2026-12-03", "time": "21:15:00", "evtDscr": "Pakken er ankommet til depot",
                 "address": {"city": "Brøndby", "countryName": "Danmark"}},
                {"date": "2026-12-04", "time": "06:40:00", "evtDscr": "Pakken er ude til levering",
                 "address": {"city": "Brøndby", "countryName": "Danmark"}},
            ],
        }
    ]
}


def test_gls_in_delivery():
    result = GLS(None).parse("12345678901", GLS_IN_DELIVERY)
    assert result.status is ParcelStatus.OUT_FOR_DELIVERY
    assert result.events[0].time == datetime.fromisoformat("2026-12-04T06:40:00+01:00")
    assert result.events[0].location == "Brøndby, Danmark"


def test_gls_parcelshop_and_not_found():
    data = {"tuStatus": [{"progressBar": {"statusInfo": "DELIVEREDPS"}, "history": []}]}
    assert GLS(None).parse("1", data).status is ParcelStatus.READY_FOR_PICKUP
    assert GLS(None).parse("1", {"tuStatus": []}).status is ParcelStatus.NOT_FOUND
