# Results summary (results/full)

560 runs. Values are mean ± 95% CI over seeds. `*` = Welch p < 0.05 vs sumo-default, `†` = vs svo-selfish.

## Throughput (veh) (higher is better)

| controller | low | medium | high | saturated |
|---|---|---|---|---|
| sumo-default | 130.8 ± 4.9 | 264.8 ± 7.3 | 393.5 ± 8.5 | 494.1 ± 4.5† |
| svo-altruistic | 130.8 ± 4.9 | 264.8 ± 7.3 | 393.5 ± 8.5 | 526.8 ± 5.8* |
| svo-mixed | 130.8 ± 4.9 | 264.8 ± 7.3 | 393.5 ± 8.5 | 532.1 ± 5.3* |
| svo-prosocial | 130.8 ± 4.9 | 264.8 ± 7.3 | 393.5 ± 8.5 | 529.6 ± 6.4* |
| svo-selfish | 130.8 ± 4.9 | 264.8 ± 7.3 | 393.5 ± 8.5 | 528.5 ± 4.7* |

## Total delay incl. insertion (s) (lower is better)

| controller | low | medium | high | saturated |
|---|---|---|---|---|
| sumo-default | 1.9 ± 0.1† | 6.2 ± 1.2† | 73.9 ± 11.1† | 164.2 ± 3.5 |
| svo-altruistic | 2.5 ± 0.4*† | 11.7 ± 1.7*† | 51.6 ± 6.7* | 172.8 ± 6.9* |
| svo-mixed | 1.7 ± 0.3 | 8.3 ± 1.4* | 47.2 ± 7.3* | 167.6 ± 5.2 |
| svo-prosocial | 1.6 ± 0.2* | 8.3 ± 1.4* | 45.3 ± 9.2* | 169.0 ± 8.7 |
| svo-selfish | 1.6 ± 0.2* | 8.0 ± 1.2* | 47.5 ± 8.5* | 169.0 ± 6.8 |

## Time loss on road (s) (lower is better)

| controller | low | medium | high | saturated |
|---|---|---|---|---|
| sumo-default | 1.8 ± 0.1† | 5.2 ± 0.7† | 12.1 ± 0.5† | 14.9 ± 0.5† |
| svo-altruistic | 2.4 ± 0.4*† | 10.5 ± 1.2*† | 19.8 ± 0.7* | 20.4 ± 0.7* |
| svo-mixed | 1.7 ± 0.3 | 7.7 ± 1.1* | 18.9 ± 0.9* | 20.0 ± 0.7* |
| svo-prosocial | 1.5 ± 0.2* | 7.7 ± 1.1* | 18.3 ± 1.1* | 20.5 ± 0.8* |
| svo-selfish | 1.5 ± 0.2* | 7.5 ± 1.0* | 18.9 ± 0.9* | 20.6 ± 0.7* |

## Vehicles still waiting to enter (lower is better)

| controller | low | medium | high | saturated |
|---|---|---|---|---|
| sumo-default | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 91.7 ± 11.6† |
| svo-altruistic | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 55.5 ± 10.6* |
| svo-mixed | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 51.8 ± 10.9* |
| svo-prosocial | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 53.5 ± 10.6* |
| svo-selfish | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 55.1 ± 10.5* |

## Collisions (lower is better)

| controller | low | medium | high | saturated |
|---|---|---|---|---|
| sumo-default | 0.0 ± 0.0 | 0.1 ± 0.1 | 0.0 ± 0.0 | 0.0 ± 0.0 |
| svo-altruistic | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |
| svo-mixed | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |
| svo-prosocial | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |
| svo-selfish | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 | 0.0 ± 0.0 |

## Critical TTC events (<1.5 s) (lower is better)

| controller | low | medium | high | saturated |
|---|---|---|---|---|
| sumo-default | 2.7 ± 1.2† | 15.0 ± 2.1† | 34.8 ± 3.9† | 56.1 ± 4.1† |
| svo-altruistic | 0.2 ± 0.4* | 0.0 ± 0.0* | 0.8 ± 0.6* | 0.2 ± 0.3* |
| svo-mixed | 0.2 ± 0.4* | 0.3 ± 0.3* | 0.6 ± 0.4* | 0.7 ± 0.5* |
| svo-prosocial | 0.2 ± 0.4* | 0.2 ± 0.3* | 0.2 ± 0.3*† | 0.5 ± 0.4* |
| svo-selfish | 0.2 ± 0.4* | 0.1 ± 0.2* | 0.9 ± 0.6* | 0.2 ± 0.3* |

## Critical PET events (<1.0 s) (lower is better)

| controller | low | medium | high | saturated |
|---|---|---|---|---|
| sumo-default | 6.4 ± 2.1† | 18.3 ± 2.6† | 29.3 ± 3.7† | 33.5 ± 3.7† |
| svo-altruistic | 0.0 ± 0.0* | 0.0 ± 0.0* | 0.0 ± 0.0* | 0.0 ± 0.0* |
| svo-mixed | 0.0 ± 0.0* | 0.0 ± 0.0* | 0.0 ± 0.0* | 0.0 ± 0.0* |
| svo-prosocial | 0.0 ± 0.0* | 0.0 ± 0.0* | 0.0 ± 0.0* | 0.0 ± 0.0* |
| svo-selfish | 0.0 ± 0.0* | 0.0 ± 0.0* | 0.0 ± 0.0* | 0.0 ± 0.0* |

## Critical DRAC events (>3.4 m/s2) (lower is better)

| controller | low | medium | high | saturated |
|---|---|---|---|---|
| sumo-default | 11.9 ± 2.1† | 42.4 ± 3.7† | 60.0 ± 6.6† | 76.9 ± 7.6† |
| svo-altruistic | 0.0 ± 0.0* | 0.1 ± 0.2* | 0.1 ± 0.2* | 0.0 ± 0.0* |
| svo-mixed | 0.0 ± 0.0* | 0.4 ± 0.5* | 0.0 ± 0.0* | 0.0 ± 0.0* |
| svo-prosocial | 0.1 ± 0.2* | 0.3 ± 0.5* | 0.0 ± 0.0* | 0.0 ± 0.0* |
| svo-selfish | 0.0 ± 0.0* | 0.2 ± 0.3* | 0.1 ± 0.2* | 0.0 ± 0.0* |

## Ablations (svo-mixed)

| demand | variant | metric | mean ± CI | p vs full |
|---|---|---|---|---|
| high | full | mean_total_delay_s | 47.22 ± 7.26 |  |
| high | full | throughput_vehicles | 393.50 ± 8.48 |  |
| high | full | critical_ttc_events | 0.60 ± 0.44 |  |
| high | full | deadlocks | 24.15 ± 3.33 |  |
| high | full | coordinator_elections | 24.15 ± 3.33 |  |
| high | full | phi_mae_rad | 0.41 ± 0.02 |  |
| high | nocoord | mean_total_delay_s | 50.68 ± 8.37 | 0.518 |
| high | nocoord | throughput_vehicles | 393.50 ± 8.48 | 1.000 |
| high | nocoord | critical_ttc_events | 0.50 ± 0.42 | 0.731 |
| high | nocoord | deadlocks | 23.30 ± 3.02 | 0.695 |
| high | nocoord | coordinator_elections | 0.00 ± 0.00 | 0.000 |
| high | nocoord | phi_mae_rad | 0.36 ± 0.03 | 0.002 |
| high | noirl | mean_total_delay_s | 46.33 ± 7.55 | 0.859 |
| high | noirl | throughput_vehicles | 393.50 ± 8.48 | 1.000 |
| high | noirl | critical_ttc_events | 0.70 ± 0.55 | 0.768 |
| high | noirl | deadlocks | 22.60 ± 2.73 | 0.456 |
| high | noirl | coordinator_elections | 22.60 ± 2.73 | 0.456 |
| high | noirl | phi_mae_rad | 0.51 ± 0.02 | 0.000 |
| high | nomem | mean_total_delay_s | 48.22 ± 7.84 | 0.846 |
| high | nomem | throughput_vehicles | 393.50 ± 8.48 | 1.000 |
| high | nomem | critical_ttc_events | 0.30 ± 0.34 | 0.268 |
| high | nomem | deadlocks | 24.65 ± 3.51 | 0.830 |
| high | nomem | coordinator_elections | 24.65 ± 3.51 | 0.830 |
| high | nomem | phi_mae_rad | 0.42 ± 0.02 | 0.521 |
| high | oracle | mean_total_delay_s | 46.97 ± 8.08 | 0.961 |
| high | oracle | throughput_vehicles | 393.50 ± 8.48 | 1.000 |
| high | oracle | critical_ttc_events | 0.30 ± 0.34 | 0.268 |
| high | oracle | deadlocks | 24.05 ± 3.37 | 0.965 |
| high | oracle | coordinator_elections | 24.05 ± 3.37 | 0.965 |
| saturated | full | mean_total_delay_s | 167.60 ± 5.18 |  |
| saturated | full | throughput_vehicles | 532.10 ± 5.26 |  |
| saturated | full | critical_ttc_events | 0.70 ± 0.55 |  |
| saturated | full | deadlocks | 11.00 ± 1.41 |  |
| saturated | full | coordinator_elections | 11.00 ± 1.41 |  |
| saturated | full | phi_mae_rad | 0.46 ± 0.02 |  |
| saturated | nocoord | mean_total_delay_s | 169.11 ± 4.85 | 0.659 |
| saturated | nocoord | throughput_vehicles | 530.00 ± 4.84 | 0.542 |
| saturated | nocoord | critical_ttc_events | 0.40 ± 0.38 | 0.356 |
| saturated | nocoord | deadlocks | 11.25 ± 1.51 | 0.801 |
| saturated | nocoord | coordinator_elections | 0.00 ± 0.00 | 0.000 |
| saturated | nocoord | phi_mae_rad | 0.42 ± 0.04 | 0.087 |
| saturated | noirl | mean_total_delay_s | 168.07 ± 5.67 | 0.898 |
| saturated | noirl | throughput_vehicles | 529.80 ± 4.36 | 0.486 |
| saturated | noirl | critical_ttc_events | 0.60 ± 0.44 | 0.768 |
| saturated | noirl | deadlocks | 10.90 ± 1.42 | 0.917 |
| saturated | noirl | coordinator_elections | 10.90 ± 1.42 | 0.917 |
| saturated | noirl | phi_mae_rad | 0.54 ± 0.03 | 0.000 |
| saturated | nomem | mean_total_delay_s | 168.32 ± 6.45 | 0.856 |
| saturated | nomem | throughput_vehicles | 532.95 ± 5.59 | 0.818 |
| saturated | nomem | critical_ttc_events | 0.60 ± 0.53 | 0.786 |
| saturated | nomem | deadlocks | 10.20 ± 0.94 | 0.330 |
| saturated | nomem | coordinator_elections | 10.20 ± 0.94 | 0.330 |
| saturated | nomem | phi_mae_rad | 0.47 ± 0.02 | 0.614 |
| saturated | oracle | mean_total_delay_s | 172.94 ± 5.56 | 0.150 |
| saturated | oracle | throughput_vehicles | 529.65 ± 5.58 | 0.508 |
| saturated | oracle | critical_ttc_events | 0.50 ± 0.42 | 0.547 |
| saturated | oracle | deadlocks | 9.25 ± 1.05 | 0.044 |
| saturated | oracle | coordinator_elections | 9.25 ± 1.05 | 0.044 |
