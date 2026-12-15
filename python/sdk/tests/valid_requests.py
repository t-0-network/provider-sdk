"""Requests that pass their buf.validate rules, for tests whose subject is what happens after the
server has validated the request."""

# Import SDK first: it puts api/ on sys.path, which the tzero and ivms101 imports need.
import t0_provider_sdk  # noqa: F401

# isort: split
from ivms101.v1.ivms import enum_pb2, ivms101_pb2
from tzero.v1.common.common_pb2 import Decimal
from tzero.v1.payment import provider_pb2 as payment_pb2


def pay_out() -> payment_pb2.PayoutRequest:
    name = ivms101_pb2.NaturalPersonNameId(
        primary_identifier="Doe",
        name_identifier_type=enum_pb2.NATURAL_PERSON_NAME_TYPE_CODE_LEGL,
    )
    person = ivms101_pb2.Person(
        natural_person=ivms101_pb2.NaturalPerson(name=ivms101_pb2.NaturalPersonName(name_identifiers=[name]))
    )
    return payment_pb2.PayoutRequest(
        payment_id=42,
        currency="EUR",
        client_quote_id="quote-1",
        amount=Decimal(unscaled=100),
        pay_in_provider_id=7,
        payout_rate=payment_pb2.PayoutRate(rate=Decimal(unscaled=1), fix=Decimal()),
        travel_rule_data=payment_pb2.PayoutRequest.TravelRuleData(originator=[person], beneficiary=[person]),
    )
