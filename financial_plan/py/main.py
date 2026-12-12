# Check FI Calc!!!!
# Boldin
# Add taxes in 401k
# Thad would consider a 90 (s&p-voo)/ 10 (bnd) or possibly and 80/20 split between stocks and bonds for a more conservative approach.
# Bill Bingam
# Add Spouse's Social Security Income
# Incorporate Varying Std Deviation in Agressive (15.25%) and Moderate (10.25%) and Conservative (5.25%) portfolios
# Put both spouses names as beneficiaries on all accounts

import json
import os
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator, StrMethodFormatter
from calculator import RetirementPlanner
from tabulate import tabulate


def load_inputs_from_json(filename="/home/dev/py/financial_plan/input/model_data.json"):
    """Loads configuration data directly from a JSON file."""
    if not os.path.exists(filename):
        raise FileNotFoundError(f"Could not find {filename} in the current directory.")
        
    with open(filename, 'r') as file:
        data = json.load(file)
       
    return data


def run_monte_carlo(user_inputs, num_simulations=5000):
    planner = RetirementPlanner(user_inputs)
    
    # Calculate timeline boundaries
    years_to_simulate = user_inputs['expected_life_expectancy'] - user_inputs['current_age'] + 1
    final_balances = []
    
    print(f"Running {num_simulations} Monte Carlo simulations using JSON data...")
    
    for _ in range(num_simulations):
        # Build standard deviation curve based on user_inputs
        random_returns = np.random.normal(
            loc=user_inputs['expected_annual_return_rate'], 
            scale=user_inputs['expected_return_std_dev'], 
            size=years_to_simulate
        )
        df = planner.run_projection(simulation_returns=random_returns)
        final_balances.append(df.iloc[-1]['Net_Val_EOY'])
    return np.array(final_balances)


def get_simulation_metrics(balances):
    return {
        "simulation_count": len(balances),
        "median_balance": np.median(balances),
        "risk_floor": np.percentile(balances, 10),
        "depletion_probability": (balances < 0).mean()
    }


def plot_results(balances, output_filename=None, show=True):
    metrics = get_simulation_metrics(balances)

    fig, ax = plt.subplots(figsize=(10, 6.5))
    weights = np.full(len(balances), 100 / len(balances))
    ax.hist(
        balances,
        bins=50,
        weights=weights,
        edgecolor='black',
        color='skyblue',
        alpha=0.7
    )

    ax.axvline(
        metrics['median_balance'],
        color='red',
        linestyle='dashed',
        linewidth=2,
        label='Median Scenario'
    )
    ax.axvline(
        metrics['risk_floor'],
        color='orange',
        linestyle='dotted',
        linewidth=2,
        label='Downside Risk (10th Percentile)'
    )

    ax.set_title(
        'Monte Carlo Simulation: Asset Value Distribution at Max Life Expectancy',
        fontsize=12,
        pad=62
    )
    ax.set_xlabel('Net Value ($)', fontsize=10)
    ax.set_ylabel('Percentage of Simulations', fontsize=10)
    ax.xaxis.set_major_locator(MultipleLocator(5_000_000))
    ax.xaxis.set_minor_locator(MultipleLocator(1_000_000))
    ax.xaxis.set_major_formatter(StrMethodFormatter('${x:,.0f}'))
    ax.set_xlim(right=100_000_000)
    ax.tick_params(axis='x', which='major', labelsize=8, labelrotation=90)
    ax.tick_params(axis='x', which='minor', length=4, color='gray')
    ax.grid(axis='y', alpha=0.3)
    ax.legend()

    summary = (
        f"Simulations: {metrics['simulation_count']:,}\n"
        f"Median Expected Balance: ${metrics['median_balance']:,.2f}\n"
        f"10th Percentile Risk Floor: ${metrics['risk_floor']:,.2f}\n"
        f"Probability of Capital Depletion: "
        f"{metrics['depletion_probability'] * 100:.2f}%"
    )
    ax.text(
        0.5,
        1.02,
        summary,
        transform=ax.transAxes,
        horizontalalignment='center',
        verticalalignment='bottom',
        fontsize=10,
        bbox={
            'boxstyle': 'round',
            'facecolor': 'white',
            'edgecolor': 'gray',
            'alpha': 0.9
        }
    )

    fig.tight_layout()
    if output_filename:
        fig.savefig(output_filename, dpi=150, bbox_inches='tight')
    if show:
        plt.show()
    else:
        plt.close(fig)


def gen_report(
    inputs,
    report_filename="/home/dev/py/financial_plan/output/results.md",
    simulation_balances=None
):
    """
    Generates a deterministic financial report, completely overwriting old runs.
    Both tables are wrapped in markdown code blocks to preserve crisp visual spacing.
    """
    with open(report_filename, 'w') as f:
        
        # --- SECTION 1: WRITE HEADERS & INPUTS ---
        f.write("# Retirement Simulation Analysis Report\n\n")
        f.write("--- LOADED INPUTS FROM JSON ---\n")
        
        # Format the parameters into clean comma-separated strings without losing decimals
        formatted_inputs = [
            (key, f"{value:,}" if isinstance(value, (int, float)) else str(value))
            for key, value in inputs.items()
        ]

        f.write("```text\n")
        f.write(tabulate(
            formatted_inputs, 
            headers=["Parameter", "Value"], 
            tablefmt="simple", 
            disable_numparse=True
        ))
        f.write("\n```\n\n")
        
        # --- SECTION 2: MONTE CARLO SUMMARY AND CHART ---
        if simulation_balances is not None:
            metrics = get_simulation_metrics(simulation_balances)
            chart_filename = os.path.join(
                os.path.dirname(report_filename),
                'monte_carlo_distribution.png'
            )
            plot_results(
                simulation_balances,
                output_filename=chart_filename,
                show=False
            )

            f.write("--- MONTE CARLO SIMULATION METRICS ---\n")
            f.write("```text\n")
            f.write(
                f"Simulations: {metrics['simulation_count']:,}\n"
                f"Median Expected Balance: ${metrics['median_balance']:,.2f}\n"
                f"10th Percentile Risk Floor: ${metrics['risk_floor']:,.2f}\n"
                f"Probability of Capital Depletion: "
                f"{metrics['depletion_probability'] * 100:.2f}%\n"
            )
            f.write("```\n\n")
            f.write("![Monte Carlo asset distribution](monte_carlo_distribution.png)\n\n")

        # --- SECTION 3: CALCULATE PROJECTIONS ---
        planner = RetirementPlanner(inputs)
        base_projection = planner.run_projection()
        
        # Get the original column names as headers
        headers = list(base_projection.columns)
        
        # Convert rows to absolute string matrices, escaping numeric auto-formatting
        formatted_rows = []
        for _, row in base_projection.iterrows():
            formatted_row = [f"{int(val):,d}" if isinstance(val, (int, float)) else str(val) for val in row]
            formatted_rows = formatted_rows + [formatted_row]
            
        # --- SECTION 4: WRITE OUT CLEAN TABLE ENCLOSED IN CODE BLOCKS ---
        f.write("--- BASE PROJECTION (Deterministic) ---\n")
        f.write("```text\n")
        
        f.write(tabulate(
            formatted_rows, 
            headers=headers, 
            tablefmt='simple', 
            showindex=False, 
            disable_numparse=True
        ))
        f.write("\n```\n")

    print(f"Success! Overwrote and updated report at: {report_filename}")


if __name__ == "__main__":
    inputs = load_inputs_from_json()

    final_net_worths = run_monte_carlo(inputs)
    metrics = get_simulation_metrics(final_net_worths)

    print("\n--- SIMULATION METRICS FROM JSON ---")
    print(f"Simulations: {metrics['simulation_count']:,}")
    print(f"Median Expected Balance: ${metrics['median_balance']:,.2f}")
    print(f"10th Percentile Risk Floor: ${metrics['risk_floor']:,.2f}")
    print(
        "Probability of Capital Depletion: "
        f"{metrics['depletion_probability'] * 100:.2f}%"
    )

    gen_report(inputs, simulation_balances=final_net_worths)
    plot_results(final_net_worths)