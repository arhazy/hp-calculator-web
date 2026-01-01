import streamlit as st
from CoolProp.CoolProp import PropsSI

# ==========================
# CONSTANTS & DATA
# ==========================

T_COND_FIXED_C = 50.0
T_EVA_FIXED_C = 0.0
HEATING_HOURS_PER_YEAR = 2160

HTC_TABLE = {
    "Detached":      [1.58, 1.94, 2.63, 3.29, 3.80],
    "SemiDetached":  [1.54, 2.11, 2.87, 3.84, 4.28],
    "MidTerraced":   [1.54, 2.12, 2.80, 3.69, 3.93],
    "EndTerraced":   [1.63, 2.23, 2.89, 3.76, 4.21],
    "SmallFlat":     [1.44, 1.93, 2.84, 3.98, 4.61],
    "MediumFlat":    [1.21, 1.86, 2.67, 3.19, 3.29],
    "LargeFlat":     [1.13, 1.45, 1.93, 1.98, 2.78],
    "MixedUseFlat":  [1.10, 1.61, 2.60, 3.67, 4.00],
}
SAP_BANDS = ["A-B", "C", "D", "E", "F-G"]

CITY_HDD = {
    "London": 1742.08, "Oxford": 1742.08, "Reading": 1742.08,
    "Brighton": 1975.19, "Canterbury": 1975.19,
    "Southampton": 1930.99, "Portsmouth": 1930.99, "Bournemouth": 1930.99,
    "Bristol": 1638.10, "Plymouth": 1638.10, "Exeter": 1638.10,
    "Birmingham": 1878.59, "Worcester": 1878.59,
    "Nottingham": 2075.37, "Leicester": 2075.37, "Derby": 2075.37, "Coventry": 2075.37,
    "Manchester": 2238.95, "Liverpool": 2238.95, "Sheffield": 2238.95, "StokeOnTrent": 2238.95,
    "Leeds": 2323.29, "Bradford": 2323.29, "York": 2323.29,
    "Carlisle": 2264.04,
    "Newcastle": 2253.89, "Middlesbrough": 2253.89, "Sunderland": 2253.89, "Durham": 2253.89,
    "Hull": 2069.37, "KingstonUponHull": 2069.37,
    "Norwich": 2093.61, "Cambridge": 2093.61, "Ipswich": 2093.61, "Peterborough": 2093.61,
    "Glasgow": 2365.18, "Paisley": 2365.18,
    "Edinburgh": 2424.93, "Dundee": 2424.93, "Stirling": 2424.93,
    "Aberdeen": 2499.27, "Inverness": 2499.27,
    "FortWilliam": 2383.15, "Thurso": 2383.15,
    "Cardiff": 1960.21, "Swansea": 1960.21, "Newport": 1960.21, "Bangor": 1960.21,
    "Belfast": 2160.65, "Londonderry": 2160.65, "Derry": 2160.65, "Lisburn": 2160.65,
}

CO2_ELEC_KG_PER_KWH = 0.193
CO2_GAS_KG_PER_KWH  = 0.184

# ==========================
# MODEL FUNCTIONS
# ==========================

def get_htc(building_type: str, sap_band: str) -> float:
    if building_type not in HTC_TABLE:
        raise ValueError(f"Unknown building type: {building_type}")
    bands = HTC_TABLE[building_type]

    sap_band = sap_band.strip().upper()
    if sap_band in ["A-B", "AB"]:
        idx = 0
    elif sap_band == "C":
        idx = 1
    elif sap_band == "D":
        idx = 2
    elif sap_band == "E":
        idx = 3
    elif sap_band in ["F-G", "FG"]:
        idx = 4
    else:
        raise ValueError(f"Unknown SAP band: {sap_band}")

    return bands[idx]

def get_hdd(city: str) -> float:
    for key in CITY_HDD.keys():
        if key.lower() == city.lower():
            return CITY_HDD[key]
    raise ValueError(f'City "{city}" not found in HDD database.')

def calculate_annual_heat_demand(building_type: str, sap_band: str, floor_area_m2: float, city: str) -> float:
    htc = get_htc(building_type, sap_band)  # W/m²K
    hdd = get_hdd(city)                     # degree-days
    return htc * floor_area_m2 * hdd * 24.0 / 1000.0  # kWh/year

def heat_pump_model_Qcond(T_eva_c: float, T_cond_c: float, refrigerant: str, Q_demand_kW: float):
    Tevap_K = T_eva_c + 273.15
    Tcond_K = T_cond_c + 273.15
    if Tcond_K <= Tevap_K:
        raise ValueError("Condensing temperature must be higher than evaporating temperature.")

    p3 = PropsSI("P", "T", Tcond_K, "Q", 0, refrigerant)
    p2 = p3

    h1 = PropsSI("H", "T", Tevap_K, "Q", 1, refrigerant)
    s1 = PropsSI("S", "T", Tevap_K, "Q", 1, refrigerant)
    h2s = PropsSI("H", "P", p2, "S", s1, refrigerant)

    eta_compressor = 1.0
    h2 = h1 + (h2s - h1) / eta_compressor

    h3 = PropsSI("H", "T", Tcond_K, "Q", 0, refrigerant)

    m_dot = Q_demand_kW * 1000.0 / (h2 - h3)  # kg/s
    Wc_kW = m_dot * (h2 - h1) / 1000.0
    COP = Q_demand_kW / Wc_kW
    return COP, Wc_kW

def run_heating_comparison(building_type: str, sap_band: str, floor_area: float, city: str,
                           refrigerant: str, T_eva_c: float, elec_price_p_per_kWh: float, gas_price_p_per_kWh: float):

    Q_annual_kWh = calculate_annual_heat_demand(building_type, sap_band, floor_area, city)
    Q_avg_kW = Q_annual_kWh / HEATING_HOURS_PER_YEAR

    COP_HP, _ = heat_pump_model_Qcond(T_eva_c, T_COND_FIXED_C, refrigerant, Q_avg_kW)
    E_annual_HP_kWh = Q_annual_kWh / COP_HP

    E_annual_elec_heater_kWh = Q_annual_kWh
    gas_energy_input_kWh = Q_annual_kWh

    elec_price_GBP_per_kWh = elec_price_p_per_kWh / 100.0
    gas_price_GBP_per_kWh = gas_price_p_per_kWh / 100.0

    cost_HP_GBP = E_annual_HP_kWh * elec_price_GBP_per_kWh
    cost_elec_heater_GBP = E_annual_elec_heater_kWh * elec_price_GBP_per_kWh
    cost_gas_boiler_GBP = gas_energy_input_kWh * gas_price_GBP_per_kWh

    co2_HP_tonnes = E_annual_HP_kWh * CO2_ELEC_KG_PER_KWH / 1000.0
    co2_elec_heater_tonnes = E_annual_elec_heater_kWh * CO2_ELEC_KG_PER_KWH / 1000.0
    co2_gas_tonnes = gas_energy_input_kWh * CO2_GAS_KG_PER_KWH / 1000.0

    return {
        "Q_annual_kWh": Q_annual_kWh,
        "Q_avg_kW": Q_avg_kW,
        "COP_HP": COP_HP,
        "E_annual_HP_kWh": E_annual_HP_kWh,
        "cost_HP_GBP": cost_HP_GBP,
        "cost_elec_heater_GBP": cost_elec_heater_GBP,
        "cost_gas_boiler_GBP": cost_gas_boiler_GBP,
        "co2_HP_tonnes": co2_HP_tonnes,
        "co2_elec_heater_tonnes": co2_elec_heater_tonnes,
        "co2_gas_tonnes": co2_gas_tonnes,
    }

# ==========================
# STREAMLIT UI
# ==========================

st.set_page_config(page_title="Heating Comparison Calculator", layout="centered")
st.title("Heat Pump / Gas / Electric Heating Comparison")

with st.sidebar:
    st.header("Inputs")

    building_type = st.selectbox("Building type", list(HTC_TABLE.keys()), index=list(HTC_TABLE.keys()).index("MidTerraced"))
    sap_band = st.selectbox("Energy efficiency (SAP band)", SAP_BANDS, index=0)
    floor_area = st.number_input("Floor area (m²)", min_value=1.0, value=110.0, step=1.0)

    city = st.selectbox("City", sorted(CITY_HDD.keys()), index=sorted(CITY_HDD.keys()).index("Liverpool"))

    refrigerant = st.selectbox(
        "Refrigerant",
        ["R134a", "R410A", "R407C", "R290", "Ammonia", "R22", "R123", "R1234yf", "R1234ZE", "R600A", "R32", "R125", "R152A"],
        index=0
    )

    # If you later want Teva as input, uncomment:
    # T_eva_c = st.number_input("Evaporation temperature T_eva (°C)", value=T_EVA_FIXED_C, step=1.0)
    T_eva_c = T_EVA_FIXED_C

    elec_price_p = st.number_input("Electricity price (p/kWh)", min_value=0.0, value=27.0, step=0.5)
    gas_price_p = st.number_input("Gas price (p/kWh)", min_value=0.0, value=7.0, step=0.5)

    calculate = st.button("Calculate")

st.caption(f"Fixed condensing temperature: {T_COND_FIXED_C:.1f} °C | Fixed evaporating temperature: {T_EVA_FIXED_C:.1f} °C")

if calculate:
    try:
        results = run_heating_comparison(
            building_type=building_type,
            sap_band=sap_band,
            floor_area=float(floor_area),
            city=city,
            refrigerant=refrigerant,
            T_eva_c=float(T_eva_c),
            elec_price_p_per_kWh=float(elec_price_p),
            gas_price_p_per_kWh=float(gas_price_p),
        )

        st.subheader("Results")

        col1, col2 = st.columns(2)
        with col1:
            st.markdown("**ANNUAL ENERGY USE**")
            st.write(f"Heat demand: {results['Q_annual_kWh']:.0f} kWh/year")
            st.write(f"Average heating power: {results['Q_avg_kW']:.2f} kW")
            st.write(f"Heat pump COP: {results['COP_HP']:.2f}")
            st.write(f"Heat pump electricity: {results['E_annual_HP_kWh']:.0f} kWh/year")

        with col2:
            st.markdown("**ANNUAL HEATING COSTS**")
            st.write(f"Heat pump: £{results['cost_HP_GBP']:.0f}")
            st.write(f"Electric resistance heater: £{results['cost_elec_heater_GBP']:.0f}")
            st.write(f"Gas boiler: £{results['cost_gas_boiler_GBP']:.0f}")

        st.markdown("**CO₂ EMISSIONS (tonnes/year)**")
        st.write(f"Heat pump: {results['co2_HP_tonnes']:.2f} t")
        st.write(f"Electric resistance heater: {results['co2_elec_heater_tonnes']:.2f} t")
        st.write(f"Gas boiler: {results['co2_gas_tonnes']:.2f} t")

    except Exception as e:
        st.error(str(e))
else:
    st.info("Set inputs in the sidebar and click **Calculate**.")

