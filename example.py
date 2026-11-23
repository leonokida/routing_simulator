# Simple example: simulate routing with the routing_sim package
# Author: Leon Okida
# Last modification: 11/23/2026

import random

from routing_sim.network import Network
from routing_sim.packet import Packet
from routing_sim.simulation_engine.simulation_engine import SimulationEngine
from routing_sim.routing_algorithms.arborescence_routing import ArborescenceRouting
from routing_sim.topology_generation import random_graph, remove_low_connectivity_vertices

SOURCE = 0
DESTINATION = 90


def create_example_graph():
    # Connected Erdos-Renyi G(n, p) graph
    return random_graph(size=120, connectivity=0.3)


if __name__ == '__main__':
    # --- Step 1: Create the topology ---
    nx_graph = create_example_graph()
    print("Topology Nodes:", list(nx_graph.nodes))

    # --- Step 2: Select a routing algorithm ---
    ALGORITHM = ArborescenceRouting()
    print(f"Algorithm Selected: {ALGORITHM.name}")

    # --- Step 3: Build the network from the topology ---
    # remove_low_connectivity_vertices drops leaf nodes (degree <= 1),
    # which is required for ArborescenceRouting (needs edge-connectivity >= 2).
    network = Network.from_networkx_graph(remove_low_connectivity_vertices(nx_graph))
    print("Network Initialization Complete.")

    engine = SimulationEngine(network, allow_backtracking=False)

    # --- Step 4: Route without failures ---
    packet = Packet(origin_name=SOURCE, destination_name=DESTINATION)
    route = engine.simulate_routing(packet, ALGORITHM)

    if route is None:
        print("\n--- Simulation Failed ---")
        print("No successful path found between source and destination.")
    else:
        # Pick a random edge of the found route and simulate its failure.
        idx = random.randrange(len(route) - 1)
        edge_to_fail = (route[idx], route[idx + 1])
        engine.add_edge_failure(edge_to_fail)

        # --- Step 5: Route again, now the algorithm avoids the failed edge (FRR) ---
        packet_fail = Packet(origin_name=SOURCE, destination_name=DESTINATION)
        route_fail = engine.simulate_routing(packet_fail, ALGORITHM)

        print("\n--- Final Route Found ---")
        print(f"Start: {SOURCE}, End: {DESTINATION}")
        print(f"Original path: {' -> '.join(map(str, route))}")
        print(f"Failed edge: {edge_to_fail[0]} -> {edge_to_fail[1]}")
        print(f"Rerouted path: {' -> '.join(map(str, route_fail)) if route_fail else 'NO ROUTE'}")
        print(f"All hops (with backtracks): {' -> '.join(map(str, packet.hop_history))}")
