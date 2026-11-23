# Network Routing Simulation

This repository contains two packages related to routing in computer network graphs:

- **`routing_sim`** — a routing simulation engine between routers, with failure protection (Fast Reroute / FRR) and *backtracking*.
- **`machine_learning_optimization`** — a graph neural network (GNN) that predicts the optimal `λ` parameter of the `MaxFlowRouting` algorithm for a given topology.

The goal is to compare routing algorithms (Dijkstra, MaxFlowRouting and Arborescence) across different topologies and additionally use *machine learning* to automatically pick the best parameter of MaxFlowRouting.

---

## Repository structure

```
.
├── routing_sim/                              # Simulation package
│   ├── network.py                            #   Network (routers + topology)
│   ├── router.py                             #   Router
│   ├── packet.py                             #   Packet
│   ├── topology_generation.py                #   Topology generators + file reading
│   ├── routing_algorithms/                   #   Routing algorithms
│   │   ├── interface.py                      #     abstract RoutingAlgorithm interface
│   │   ├── dijkstra_routing.py               #     Dijkstra
│   │   ├── max_flow_routing.py               #     MaxFlowRouting (parameterized by λ)
│   │   └── arborescence_routing.py           #     Arborescence (Tarjan robust routing)
│   └── simulation_engine/                    #   Simulation engine (FRR + backtracking)
│       └── simulation_engine.py
├── machine_learning_optimization/            # ML package
│   ├── model.py                              #   LambdaPredictorGNN (architecture)
│   ├── dataset/                              #   generated dataset (.pt)
│   └── model/                                #   trained weights (.pth)
├── topologies/                               #   Real topologies (edgelist) for testing
├── optimization_dataset.py                   #   Generates the training dataset
├── train_model.py                            #   Trains the GNN
├── experiment_comparison_v2.py               #   Experiment comparing the 3 algorithms
├── comparison_metrics.py                     #   Computes and saves comparison metrics
└── run_*.sh                                  #   Execution scripts
```

---

## Installation

The project uses a virtual environment (`venv/`) and the dependencies are in `requirements.txt`:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Dependencies:

| package           | what it is used for                                  |
|-------------------|------------------------------------------------------|
| `networkx`        | graphs, connectivity, shortest path, max flow        |
| `tqdm`            | progress bars in the experiments                     |
| `torch`           | deep learning framework                              |
| `torch_geometric` | GNNs (GCNConv) and DataLoaders for graphs            |

> Simulations run on CPU. Training the GNN is much faster on a GPU (`cuda`).

---

# 1. The `routing_sim` package

## 1.1 Core concepts

| Class / module             | Responsibility                                                        |
|-----------------------------|-----------------------------------------------------------------------|
| `Network`                   | Set of `routers` + `topology` graph (with `weight` and `capacity`).   |
| `Router`                    | A node of the network; picks the next hop via an algorithm.          |
| `Packet`                    | A message to route; stores route, history, failures, backtracks.     |
| `RoutingAlgorithm` (ABC)    | Interface of a routing algorithm (`initial_setup`, `calculate_next_hop`, `handle_failure`). |
| Concrete algorithms         | `DijkstraRouting`, `MaxFlowRouting`, `ArborescenceRouting`.           |
| `SimulationEngine`          | Runs the simulation step by step with FRR and *backtracking*.        |

A `Packet` stores:

- `origin` / `destination` — start and end points.
- `final_route` — the final route (list of routers forming the accepted path).
- `hop_history` — every router visited (including attempts and *backtracks*).
- `visited` — set of routers already visited in the current run (avoids loops).
- `backtrack_count` / `found_failures` — counters of backtracks and detected failures.

## 1.2 Routing algorithms

All of them inherit from `RoutingAlgorithm` and implement:

- `initial_setup(source, dest, global_topology)` — preparation before simulation.
- `calculate_next_hop(source, dest, global_topology, visited_names)` — returns the next hop or `None` when options run out.
- `handle_failure(source, dest)` — action taken when a hop fails (switches to an alternative route).

### `DijkstraRouting`
Shortest-path routing. On a hop failure, it tries the neighbors in **ascending order of shortest-path length**.

### `MaxFlowRouting(lambda_val=0.8)`
Combines **shortest path** and **max flow** into a single score per neighbor:

```
score = (λ · MaxFlow) + (−(1 − λ) · ShortestPath)
```

- Small `λ` → behaves like shortest path.
- Large `λ` → tends to balance load / pick more diverse paths.
- `λ ∈ [0, 1]` (default value is `0.8`).

### `ArborescenceRouting`
Robust routing via packing of rooted arborescences (Tarjan's algorithm). It generates `c` **link-disjoint** paths (where `c` is the edge-connectivity of the graph), providing ready-made alternatives without needing *backtracking*.

> **Requirement:** it needs edge-connectivity `≥ 2`. Use `remove_low_connectivity_vertices()` on the topology before building it, otherwise the algorithm raises an exception.

## 1.3 Topology generators

`topology_generation.py` offers generators (with `weight=1` and `capacity=1` by default):

```python
from routing_sim.topology_generation import (
    random_graph,                          # Erdős–Rényi G(n, p), connected, edge-connectivity ≥ 2
    small_world_graph,                     # Watts–Strogatz small-world
    preferential_attachment_graph,         # Barabási–Albert
    read_graph,                            # reads an edgelist file
    remove_low_connectivity_vertices,      # removes leaves (degree ≤ 1)
)

g = random_graph(size=100, connectivity=0.2)   # connected G(100, 0.2)
```

Topology files are simple **edgelistes** (two columns: `source target`), like those in the `topologies/` folder:

```python
g = read_graph("topologies/chinanet.txt")
g = remove_low_connectivity_vertices(g)        # recommended for Arborescence
```

## 1.4 Example: basic simulation

```python
import networkx as nx
from routing_sim.network import Network
from routing_sim.packet import Packet
from routing_sim.simulation_engine.simulation_engine import SimulationEngine
from routing_sim.routing_algorithms.dijkstra_routing import DijkstraRouting
from routing_sim.topology_generation import random_graph

# 1) Topology
topology = random_graph(size=100, connectivity=0.2)

# 2) Build the network from the graph
network = Network.from_networkx_graph(topology)

# 3) Routing algorithm
algorithm = DijkstraRouting()

# 4) Simulate routing a packet
source, dest = 0, 42
packet = Packet(origin_name=source, destination_name=dest)
engine = SimulationEngine(network, allow_backtracking=True)

route = engine.simulate_routing(packet, algorithm)

if route:
    print("Route:", " -> ".join(map(str, route)))
    print("Total hops (hop_history):", len(packet.hop_history) - 1)
else:
    print("No possible route between", source, "and", dest)
```

`SimulationEngine.simulate_routing(packet, algorithm)` returns the `final_route` (a list) on success, or `None`.

- `allow_backtracking=True` (default) lets the engine backtrack when a path has no exit.
- `allow_backtracking=False` is recommended for `ArborescenceRouting` (the paths are already disjoint).

## 1.5 Example: simulating failures (FRR / Fast Reroute)

The engine simulates edge failures and makes the algorithm route around them:

```python
from routing_sim.network import Network
from routing_sim.packet import Packet
from routing_sim.simulation_engine.simulation_engine import SimulationEngine
from routing_sim.routing_algorithms.max_flow_routing import MaxFlowRouting
from routing_sim.topology_generation import random_graph

network = Network.from_networkx_graph(random_graph(size=100, connectivity=0.2))
source, dest = 0, 42

# Route without failures
engine = SimulationEngine(network, allow_backtracking=True)
packet1 = Packet(origin_name=source, destination_name=dest)
route = engine.simulate_routing(packet1, MaxFlowRouting(lambda_val=0.8))

# Inject the failure of an edge from the found route
u, v = route[0], route[1]
engine.add_edge_failure((u, v))   # registers both (u,v) and (v,u) as failed

# Re-simulate: the algorithm routes around the failure (FRR)
packet2 = Packet(origin_name=source, destination_name=dest)
route_fail = engine.simulate_routing(packet2, MaxFlowRouting(lambda_val=0.8))

print("Original route:", " -> ".join(map(str, route)))
print("Rerouted route:", " -> ".join(map(str, route_fail)))
```

`engine.add_edge_failure((u, v))` marks an edge as failed (in both directions). On each failure, the algorithm calls `handle_failure` to advance to the next alternative.

## 1.6 Comparison metrics

`comparison_metrics.py` computes metrics and writes them to a CSV:

| column                 | meaning                                                        |
|------------------------|----------------------------------------------------------------|
| `Experiment_Name`      | instance name                                                  |
| `Algorithm`            | algorithm name                                                 |
| `Route_Length`         | hops of the final route                                       |
| `Total_Hops`           | total hops (includes backtracks/attempts)                      |
| `Total_Degree`         | sum of degrees of the route nodes                              |
| `Avg_Alternate_Routes` | average alternate routes across the internal route nodes       |
| `Backtracks`           | number of backtracks                                          |
| `Stretch`              | `(len(route) − 1) − shortest_dist_after_failure` (additive)   |
| `Stretch_Ratio`        | `(len(route) − 1) / shortest_dist_after_failure`               |

```python
from comparison_metrics import compute_comparison_metrics

compute_comparison_metrics(
    file_path="results.csv",
    experiment_name="0-42 without failures",
    algorithm=algorithm,
    packet=packet1,
    global_topology=network.topology,
    failed_edges=engine.failed_edges,
)
```

---

# 2. The `machine_learning_optimization` package

## 2.1 What the package does

The problem: **which `λ` to use in `MaxFlowRouting` for each topology?** The optimal answer depends on the network structure, so instead of guessing, a GNN is trained to **predict the optimal `λ`** given the topology.

- The optimal `λ` is found by search: for each topology, several `λ` values are tested, the average *stretch* after failures is measured, and the one with the lowest average *stretch* is chosen (see `optimization_dataset.py`).
- The GNN (`LambdaPredictorGNN`) learns to map a topology → optimal `λ`.

## 2.2 Architecture: `LambdaPredictorGNN`

In `machine_learning_optimization/model.py`:

- 3 `GCNConv` layers (node input → hidden → hidden → hidden).
- `global_mean_pool` (global pool to represent the whole graph).
- Linear layer + `sigmoid` → scalar output in `[0, 1]` (a `λ`).

```python
from machine_learning_optimization.model import LambdaPredictorGNN

model = LambdaPredictorGNN(in_channels=1, hidden_channels=64)
```

`in_channels` is the number of features per node (the pipeline uses **normalized degree** = 1 feature).

## 2.3 Generate the dataset

`optimization_dataset.py` builds the dataset from real topologies (`topologies/`) and randomly generated ones:

```bash
source venv/bin/activate
python3 optimization_dataset.py
```

Output: `machine_learning_optimization/dataset/routing_optimization_dataset.pt`

The pipeline:

1. Collects real topologies (ChinaNet, Geant, Internet2, RNP) + random topologies (Erdős–Rényi, Small-World, Barabási–Albert).
2. For each topology, for each non-adjacent node pair and each `λ` value, runs `MaxFlowRouting`, injects a failure, recomputes the *stretch*, and averages the results.
3. Picks the `λ` with the lowest average *stretch* and stores the graph with label `y = λ`.
4. Converts each graph to the PyTorch Geometric format (`Data(x, edge_index, y)`) and saves the `.pt`.

> Processing is parallelized with `ProcessPoolExecutor`.

## 2.4 Train the model

```bash
source venv/bin/activate
python3 train_model.py
```

Output: `machine_learning_optimization/model/best_lambda_predictor_gnn.pth`

Training details (`train_model.py`):

- 80% train / 20% validation split (`DataLoader` from PyTorch Geometric).
- `Adam` optimizer (lr=0.001), `MSELoss` loss.
- **Early stopping** with `patience` and **checkpoint** of the best validation model.

## 2.5 Using the trained model (predicting `λ`)

To predict the optimal `λ` of a new topology, convert it to the PyG format and run it through the network:

```python
import networkx as nx
import torch
from torch_geometric.data import Data
from machine_learning_optimization.model import LambdaPredictorGNN
from routing_sim.topology_generation import random_graph

def topology_to_pyg(G: nx.Graph) -> Data:
    """Convert a networkx graph to a PyTorch Geometric Data."""
    mapping = {node: i for i, node in enumerate(G.nodes())}
    G = nx.relabel_nodes(G, mapping)

    # bidirectional edge_index
    edges = torch.tensor(list(G.edges()), dtype=torch.long).t().contiguous()
    edge_index = torch.cat([edges, edges.flip(0)], dim=1)

    # per-node feature: normalized degree
    degrees = [d for _, d in G.degree()]
    max_deg = max(degrees) if degrees else 1.0
    x = torch.tensor([[d / max_deg] for d in degrees], dtype=torch.float)

    batch = torch.zeros(G.num_nodes, dtype=torch.long)
    return Data(x=x, edge_index=edge_index, batch=batch)

device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

model = LambdaPredictorGNN(in_channels=1, hidden_channels=64).to(device)
model.load_state_dict(
    torch.load("machine_learning_optimization/model/best_lambda_predictor_gnn.pth",
               weights_only=True)
)
model.eval()

topology = random_graph(size=100, connectivity=0.2)
data = topology_to_pyg(topology).to(device)

with torch.no_grad():
    lambda_optimal = model(data.x, data.edge_index, data.batch).item()

print(f"Optimal λ predicted for this topology: {lambda_optimal:.3f}")
```

With the predicted `λ`, use it in routing:

```python
from routing_sim.routing_algorithms.max_flow_routing import MaxFlowRouting
algorithm = MaxFlowRouting(lambda_val=lambda_optimal)
```

---

# 3. Full pipeline (comparative experiment)

`experiment_comparison_v2.py` compares the three algorithms — `DijkstraRouting`, `MaxFlowRouting` (with `λ` predicted by the GNN), and `ArborescenceRouting` — across several topologies, computing the metrics from section 1.6:

```bash
source venv/bin/activate
python3 experiment_comparison_v2.py     # or: ./run_experiment_comparison_v2.sh
```

Output: CSVs in `results_comparison_v2/` (one per topology type).

The pipeline per run:

1. Loads the trained GNN.
2. For each topology, predicts the optimal `λ` and builds the three algorithms.
3. Routes node pairs with and without failures, saving the metrics to CSV.

---

## Execution scripts

| script                                  | what it does                                             |
|-----------------------------------------|----------------------------------------------------------|
| `run_optimization_dataset.sh`           | generates the training dataset (.pt)                     |
| `run_train_model.sh`                    | trains the GNN and saves the best checkpoint (.pth)      |
| `run_experiment_comparison_v2.sh`       | runs the comparative experiment                          |

All of them activate the `venv`, install the dependencies, and run the corresponding Python script.

---

## Notes

- The packages do not export anything in their `__init__.py` (they are empty); import directly from the modules, e.g.
  `from routing_sim.network import Network` or
  `from machine_learning_optimization.model import LambdaPredictorGNN`.
- `example.py` was previously **outdated** against the current API (it used an old signature of `SimulationEngine.simulate_routing`). The examples in this README reflect the current code.
