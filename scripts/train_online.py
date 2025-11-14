#!/usr/bin/env python3
"""
AFlow-ROLL Online Training Script

Launch online reinforcement learning training for workflow generation.

Usage:
    python scripts/train_online.py --config configs/online_training.yaml
    python scripts/train_online.py --config configs/online_training.yaml max_steps=500
"""

import sys
import os
from pathlib import Path

# Add paths
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))
sys.path.insert(0, str(Path("/home/claude-user/ROLL")))
sys.path.insert(0, str(Path("/home/claude-user/ROLL/examples")))
sys.path.insert(0, str(Path("/home/claude-user/AFlow")))

# Set environment variables
os.environ["PYTHONPATH"] = f"{project_root}:{os.environ.get('PYTHONPATH', '')}"

# Import ROLL's training script
from start_rlvr_pipeline import main as roll_main

if __name__ == "__main__":
    """
    This script is a thin wrapper around ROLL's start_rlvr_pipeline.py

    Key differences from standard ROLL training:
    1. Uses our OnlineWorkflowRewardWorker (not static reward worker)
    2. Uses our prepared data (problems, not pre-computed workflows)
    3. Real-time workflow execution and evaluation

    The actual training logic is in ROLL's RLVR pipeline.
    Our customization is in:
    - configs/online_training.yaml (configuration)
    - core/online_workflow_reward_worker.py (reward computation)
    - data/train_data.jsonl (training data)
    """

    # Launch ROLL training
    print("=" * 80)
    print("AFlow-ROLL Online Training")
    print("=" * 80)
    print(f"Project root: {project_root}")
    print(f"Config: {sys.argv}")
    print("=" * 80)
    print()

    # Call ROLL's main function
    roll_main()
