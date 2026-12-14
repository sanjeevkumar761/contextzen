"""Fixture financial rows with access checks and deterministic Decimal calculations."""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from contextzen.models import (
    AppError,
    FinancialComparison,
    FinancialFixture,
    FinancialRow,
    FinancialsInput,
    FinancialValues,
    Principal,
    SourceError,
)


def rounded(value: Decimal | None) -> str | None:
    return (
        str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)) if value is not None else None
    )


def margin(row: FinancialRow) -> Decimal | None:
    return row.earnings / row.revenue * 100 if row.revenue else None


def values(row: FinancialRow) -> FinancialValues:
    return FinancialValues(
        revenue=str(row.revenue.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        earnings=str(row.earnings.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
        net_margin_percent=rounded(margin(row)),
    )


class FixtureFinancials:
    def __init__(
        self,
        fixture: FinancialFixture,
        principal: Principal,
        as_of: date,
        *,
        fail: bool = False,
    ) -> None:
        self.fixture = fixture
        self.principal = principal
        self.as_of = as_of
        self.fail = fail

    async def query(
        self,
        request: FinancialsInput,
    ) -> tuple[FinancialComparison | None, list[str]]:
        if request.period <= request.comparison_period:
            raise AppError("Current quarter must be later than the comparison quarter.")
        if self.fail:
            raise SourceError("Financial source unavailable (injected fixture failure).")
        rows = [
            row
            for row in self.fixture.rows
            if row.company.casefold() == request.company.casefold()
            and row.period in {request.period, request.comparison_period}
            and row.published_at <= self.as_of
            and row.collection in self.principal.collections
            and row.access_group in self.principal.groups
        ]
        by_period: dict[str, FinancialRow] = {}
        for row in rows:
            if row.period in by_period:
                raise SourceError(
                    "Duplicate visible financial rows; no restatement policy is defined."
                )
            by_period[row.period] = row
        if set(by_period) != {request.period, request.comparison_period}:
            return None, [
                "Two authorized, published financial periods are required. "
                "Missing, future, or inaccessible rows are not zero performance."
            ]
        current, previous = by_period[request.period], by_period[request.comparison_period]
        if current.currency != previous.currency or current.unit != previous.unit:
            raise SourceError("Financial periods have different currencies or units.")
        current_margin, previous_margin = margin(current), margin(previous)
        limitations = []
        if previous.revenue <= 0:
            limitations.append("Revenue growth is undefined: comparison revenue is not positive.")
        if previous.earnings <= 0:
            limitations.append(
                "Earnings growth is undefined: comparison earnings are not positive."
            )
        if current_margin is None or previous_margin is None:
            limitations.append("Net margin and its change are undefined for a zero-revenue period.")
        return FinancialComparison(
            company=current.company,
            period=request.period,
            comparison_period=request.comparison_period,
            currency=current.currency,
            unit=current.unit,
            current=values(current),
            comparison=values(previous),
            revenue_change=str(
                (current.revenue - previous.revenue).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
            ),
            revenue_change_percent=rounded(
                (current.revenue - previous.revenue) / previous.revenue * 100
                if previous.revenue > 0
                else None
            ),
            earnings_change=str(
                (current.earnings - previous.earnings).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
            ),
            earnings_change_percent=rounded(
                (current.earnings - previous.earnings) / previous.earnings * 100
                if previous.earnings > 0
                else None
            ),
            net_margin_change_pp=rounded(
                current_margin - previous_margin
                if current_margin is not None and previous_margin is not None
                else None
            ),
        ), limitations
