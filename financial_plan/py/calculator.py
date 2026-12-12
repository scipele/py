# calculator.py
from datetime import date

import pandas as pd
import numpy as np

class RetirementPlanner:
    def __init__(self, params):
        self.inp = params  # renamed from self.params
        self.cd = None     # will hold detailed calculation data (list of dicts)

    def get_inflation_adjusted_expense(self, age):
        """Returns retirement expenses adjusted for inflation up to the given age."""
        years_elapsed = age - self.inp['current_age']
        inflation_factor = (1 + self.inp['expected_annual_inflation_rate']) ** years_elapsed
        return self.inp['expected_retirement_expenses'] * inflation_factor

    def get_social_security_income(self, year):
        """Return primary, spouse, combined, and potential survivor benefits."""
        schedule = self.inp.get('social_security_schedule', [])

        if schedule:
            benefit_row = next(
                (
                    row for row in schedule
                    if row['start_year'] <= year <= row['end_year']
                ),
                None
            )

            if benefit_row is None and self.inp.get(
                'repeat_last_social_security_benefit', True
            ):
                last_row = max(schedule, key=lambda row: row['end_year'])
                if year > last_row['end_year']:
                    benefit_row = last_row

            if benefit_row is None:
                primary_income = 0
                spouse_income = 0
            else:
                spouse_income = benefit_row.get('spouse_annual_benefit', 0)
                combined_income = benefit_row.get('combined_annual_benefit', 0)

                if self.inp.get(
                    'social_security_benefits_in_todays_dollars',
                    False
                ):
                    inflation_factor = (
                        1 + self.inp['expected_annual_inflation_rate']
                    ) ** max(
                        0,
                        year - self.inp.get('projection_start_year', 2026)
                    )
                    spouse_income *= inflation_factor
                    combined_income *= inflation_factor

                primary_income = max(0, combined_income - spouse_income)

            survivor_percent = self.inp.get(
                'social_security_survivor_benefit_percent',
                1.0
            )
            survivor_income = max(
                spouse_income,
                primary_income * survivor_percent
            )

            return (
                primary_income,
                spouse_income,
                primary_income + spouse_income,
                survivor_income
            )

        # Preserve compatibility with the original single-benefit model.
        start_age = self.inp['expected_age_of_social_security_benefits']
        age = self.inp['current_age'] + (
            year - self.inp.get('projection_start_year', 2026)
        )
        if age < start_age:
            return 0, 0, 0, 0

        years_since_eligibility = age - start_age
        primary_income = (
            self.inp['expected_initial_income_social_security']
            * (1 + self.inp['expected_annual_inflation_rate'])
            ** years_since_eligibility
        )
        return primary_income, 0, primary_income, primary_income

    def get_company_equity_payment(self, year):
        """Return principal, interest, and total private-company proceeds."""
        schedule = self.inp.get('company_equity_payment_schedule', [])
        if schedule:
            annual_payments = [
                payment for payment in schedule
                if int(payment['actual_payment_date'][:4]) == year
            ]
            principal = sum(payment.get('principal', 0) for payment in annual_payments)
            interest = sum(payment.get('interest', 0) for payment in annual_payments)
            return principal, interest, principal + interest

        # Preserve compatibility with the original annual approximation.
        equity_value = self.inp['company_equity_value']
        upfront_percent = self.inp.get('company_equity_upfront_percent', 0.25)
        upfront_year = self.inp.get('company_equity_upfront_year', 2026)
        remaining_years = self.inp.get(
            'company_equity_remaining_payout_years',
            5
        )
        upfront_payment = equity_value * upfront_percent
        annual_payment = (equity_value - upfront_payment) / remaining_years

        if year == upfront_year:
            return upfront_payment, 0, upfront_payment
        if upfront_year < year <= upfront_year + remaining_years:
            return annual_payment, 0, annual_payment
        return 0, 0, 0

    def get_company_equity_investment_return(self, year, rate):
        """Estimate return earned after each dated company payment arrives."""
        schedule = self.inp.get('company_equity_payment_schedule', [])
        if not schedule:
            _, _, annual_payment = self.get_company_equity_payment(year)
            return annual_payment * rate

        year_end = date(year, 12, 31)
        return sum(
            (
                payment.get('principal', 0) + payment.get('interest', 0)
            )
            * rate
            * max(
                0,
                (year_end - date.fromisoformat(
                    payment['actual_payment_date']
                )).days
            )
            / (year_end - date(year, 1, 1)).days
            for payment in schedule
            if int(payment['actual_payment_date'][:4]) == year
        )

    def run_projection(self, simulation_returns=None):
        # Generates cash flow projection.
        # If simulation_returns (list of random rates) is provided, runs stochastic.
        # Otherwise runs deterministic (flat rate).
        # Populates self.cd with detailed yearly calculation data.
        
        current_year = self.inp.get('projection_start_year', 2026)
        age = self.inp['current_age']

        savings = (
            self.inp['current_savings_other'] +
            self.inp['current_savings_401k']
        )

        self.cd = []
        year_idx = 0
        investment_return = 0

        tax_rate = self.inp.get(
            'estimated_retirement_tax_rate',
            0.0
        )

        # Use retirement age if provided, otherwise use current age
        retirement_age = self.inp.get(
            'expected_retirement_age',
            self.inp['current_age']
        )

        while age <= self.inp['expected_life_expectancy']:

            # --------------------------------------------------------
            # 1. Equity Payout
            # --------------------------------------------------------

            (
                equity_principal,
                equity_interest,
                equity_payment
            ) = self.get_company_equity_payment(current_year)

            if equity_payment == 0:
                equity_payment = self.inp['annual_contribution']

            savings += equity_payment

            # --------------------------------------------------------
            # 2. Home Downsizing Cash Infusion
            # --------------------------------------------------------

            home_downsize_cash = 0

            if current_year == self.inp.get(
                'home_downsizing_year',
                0
            ):

                home_downsize_cash = self.inp.get(
                    'home_downsizing_estim_cash_infusion',
                    0
                )

                savings += home_downsize_cash

            # --------------------------------------------------------
            # 3. Child Expenses
            # --------------------------------------------------------

            child_expenses = 0

            if year_idx <= self.inp.get(
                'expected_duration_of_child_expenses',
                0
            ):

                child_expenses = self.inp.get(
                    'expected_child_expenses',
                    0
                )

                savings -= child_expenses

            # --------------------------------------------------------
            # 4. Investment Returns
            # --------------------------------------------------------

            investment_return = 0

            if age > self.inp['current_age']:

                rate = (
                    simulation_returns[year_idx]
                    if simulation_returns is not None
                    else self.inp['expected_annual_return_rate']
                )

                if equity_principal or equity_interest:
                    company_equity_return = (
                        self.get_company_equity_investment_return(
                            current_year,
                            rate
                        )
                    )
                    pre_payment_savings = savings - equity_payment
                    investment_return = (
                        pre_payment_savings * rate
                        + company_equity_return
                    )
                    savings = (
                        pre_payment_savings
                        + equity_payment
                        + investment_return
                    )
                else:
                    investment_return = savings * rate
                    savings *= (1 + rate)

            # --------------------------------------------------------
            # 5. Social Security
            # --------------------------------------------------------

            (
                ss_primary_income,
                ss_spouse_income,
                ss_income,
                ss_survivor_income
            ) = self.get_social_security_income(current_year)

            # --------------------------------------------------------
            # 6. Retirement Expenses
            # --------------------------------------------------------

            expenses = self.get_inflation_adjusted_expense(age)

            # Gross up withdrawal for taxes
            if age >= retirement_age and tax_rate > 0:

                gross_withdrawal = (
                    expenses / (1 - tax_rate)
                )

            else:

                gross_withdrawal = expenses

            savings -= gross_withdrawal

            savings += ss_income

            # --------------------------------------------------------
            # 7. Store Detailed Calculation Data
            # --------------------------------------------------------

            self.cd.append({
                "Age": age,
                "Year": current_year,

                "Home_Downsz": home_downsize_cash,

                "Child_Exp": child_expenses,

                "Equity_Principal": equity_principal,

                "Equity_Interest": equity_interest,

                "Equity_Pmt": equity_payment,

                "Expenses": expenses,

                "Gross_Withdrawal": gross_withdrawal,

                "SS_Primary": ss_primary_income,

                "SS_Spouse": ss_spouse_income,

                "SS_Income": ss_income,

                "SS_Survivor_if_Primary_Dies": ss_survivor_income,

                "Investment_Return": investment_return,

                "Net_Val_EOY": savings
            })

            # --------------------------------------------------------
            # 8. Move to Next Year
            # --------------------------------------------------------

            age += 1
            current_year += 1
            year_idx += 1

        return pd.DataFrame(self.cd)