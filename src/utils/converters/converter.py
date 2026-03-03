from collections import defaultdict
from decimal import Decimal
from typing import Optional, TypedDict, Union

from src.types import EmptyDict

from .constants import CURRENCY_SYMBOLS_MAP


class ConverterInstancePriceDict(TypedDict):
    instance_id: int
    price: Optional[Decimal]
    currency_id: Optional[str]


class ConverterResponseDict(TypedDict):
    price: str
    currency_id: str
    symbol: Optional[str]


class CurrencyConverter:
    def __init__(self):
        from src.service.exchanges.provider import CurrencyExchangeProvider

        self._provider = CurrencyExchangeProvider()
        self._exchanges: dict[str, Decimal] = {}

    async def update_exchanges(self) -> None:
        """Обновить/установить курс валют в атрибут `exchanges`"""

        exchanges = await self._provider.get_daily_exchanges()
        for currency, value in exchanges.items():
            self._exchanges[currency] = value["rate"]

    async def convert(
        self,
        *,
        to_currencies_ids: list[str],
        instance_price: ConverterInstancePriceDict,
    ) -> list[ConverterResponseDict]:
        """
        Конвертация цены в нужные валюты

        :param to_currencies_ids: Список валют, в которые необходимо конвертировать
        :param prices: Цена
        """

        await self.update_exchanges()

        rub_price = self._convert_price_to_ruble(
            instance_price["price"], instance_price["currency_id"]
        )
        instance_id = instance_price["instance_id"]

        converted_prices: dict[int, list[ConverterResponseDict]] = defaultdict(list)
        for target_currency in to_currencies_ids:
            rate = self.exchanges.get(target_currency, Decimal(1))
            symbol = self.get_currency_symbol(target_currency)

            price: Decimal = (rub_price / rate).quantize(Decimal("1.000"))
            converted_prices[instance_id].append(
                self._form_response_dict_for_price(price, target_currency, symbol)
            )

        return converted_prices[instance_id]

    async def batch_convert(
        self, *, to_currencies_ids: list[str], prices: list[ConverterInstancePriceDict]
    ) -> dict[int, list[ConverterResponseDict]]:
        """
        Конвертация списка цен в нужные валюты

        :param to_currencies_ids: Список валют, в которые необходимо конвертировать
        :param prices: Список цен товаров
        """

        await self.update_exchanges()

        rub_prices = [
            {
                "instance_id": price["instance_id"],
                "price": self._convert_price_to_ruble(
                    price["price"], price["currency_id"]
                ),
                "currency_id": "RUB",
            }
            for price in prices
        ]

        converted_prices: dict[int, list[ConverterResponseDict]] = defaultdict(list)
        for target_currency in to_currencies_ids:
            rate = self.exchanges.get(target_currency, Decimal(1))
            symbol = self.get_currency_symbol(target_currency)

            for rub_instance_prices in rub_prices:
                rub_price: Decimal = rub_instance_prices["price"]

                price = (rub_price / rate).quantize(Decimal("1.000"))
                converted_prices[rub_instance_prices["instance_id"]].append(
                    self._form_response_dict_for_price(price, target_currency, symbol)
                )

        return converted_prices

    async def convert_exchange_rate_to_user_currency(
        self, user_currency_id: str
    ) -> Union[dict[str, Decimal], EmptyDict]:
        """
        Сконвертировать курс валют к валюте пользователя

        :param user_currency_id: Код валюты пользователя
        :return: Словарь из конвертированных курсов, либо пустой словарь
        """

        await self.update_exchanges()

        if user_currency_id == "RUB":
            return self.exchanges

        converted_exchanges = {}
        rate = self.exchanges[user_currency_id]
        for code, value in self.exchanges.items():
            value: Decimal
            converted_exchanges[code] = Decimal(1 / value * rate).quantize(
                Decimal("1.00")
            )

        converted_exchanges["RUB"] = 1 / self.exchanges[user_currency_id]

        return converted_exchanges

    def _convert_price_to_ruble(
        self, price: Optional[Union[Decimal, float]], currency_id: Optional[str]
    ) -> Decimal:
        """Конвертирует цену товара в цену в рублях"""

        if not price or not currency_id:
            return Decimal(0)

        exchange_rate = self.exchanges.get(currency_id, Decimal(0))
        rub_price = Decimal(price) * exchange_rate

        return rub_price

    def _form_response_dict_for_price(
        self, price: Union[str, Decimal], currency_id: str, symbol: Optional[str] = None
    ) -> ConverterResponseDict:
        """Получает итоговый словарь для одной валюты"""

        if price == "0":
            price = "Уточняйте"

        price_dict: ConverterResponseDict = {
            "price": str(price),
            "currency_id": currency_id,
            "symbol": symbol,
        }
        return price_dict

    @staticmethod
    def get_currency_symbol(currency_id: str) -> Optional[str]:
        """Получает символ валюты по его буквенному ISO-коду"""

        code = currency_id.upper()
        return CURRENCY_SYMBOLS_MAP.get(code, code)

    @property
    def exchanges(self):
        return self._exchanges
