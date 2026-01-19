#!/bin/bash

# E2E Test Runner Script
# Usage: ./run_tests.sh [level] [options]

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Default values
LEVEL="all"
VERBOSE=""
STOP_ON_FAILURE=""
PARALLEL=""
COVERAGE=""

# Help message
show_help() {
    echo "E2E Test Runner for Claude Monitor"
    echo ""
    echo "Usage: ./run_tests.sh [LEVEL] [OPTIONS]"
    echo ""
    echo "Levels:"
    echo "  all          Run all tests (default)"
    echo "  infra        Run infrastructure tests only (Level 1)"
    echo "  integration  Run integration tests only (Level 2)"
    echo "  functional   Run functional tests only (Level 3)"
    echo "  scenario     Run E2E scenario tests only (Level 4)"
    echo ""
    echo "Options:"
    echo "  -v, --verbose       Show verbose output"
    echo "  -x, --stop          Stop on first failure"
    echo "  -p, --parallel      Run tests in parallel"
    echo "  -c, --coverage      Generate coverage report"
    echo "  -h, --help          Show this help message"
    echo ""
    echo "Examples:"
    echo "  ./run_tests.sh                    # Run all tests"
    echo "  ./run_tests.sh infra              # Run infrastructure tests"
    echo "  ./run_tests.sh scenario -v        # Run scenario tests with verbose output"
    echo "  ./run_tests.sh all -x -c          # Run all tests, stop on failure, with coverage"
}

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        all|infra|integration|functional|scenario)
            LEVEL="$1"
            shift
            ;;
        -v|--verbose)
            VERBOSE="-v"
            shift
            ;;
        -x|--stop)
            STOP_ON_FAILURE="-x"
            shift
            ;;
        -p|--parallel)
            PARALLEL="-n auto"
            shift
            ;;
        -c|--coverage)
            COVERAGE="--cov=. --cov-report=html --cov-report=term"
            shift
            ;;
        -h|--help)
            show_help
            exit 0
            ;;
        *)
            echo -e "${RED}Unknown option: $1${NC}"
            show_help
            exit 1
            ;;
    esac
done

# Activate virtual environment if exists
if [[ -d "$SCRIPT_DIR/.venv" ]]; then
    echo -e "${BLUE}Activating virtual environment (.venv)${NC}"
    source "$SCRIPT_DIR/.venv/bin/activate"
elif [[ -d "$SCRIPT_DIR/venv" ]]; then
    echo -e "${BLUE}Activating virtual environment (venv)${NC}"
    source "$SCRIPT_DIR/venv/bin/activate"
fi

# Check if pytest is available
if ! command -v pytest &> /dev/null; then
    echo -e "${RED}Error: pytest is not installed${NC}"
    echo "Install with:"
    echo "  cd $SCRIPT_DIR"
    echo "  uv venv .venv"
    echo "  source .venv/bin/activate"
    echo "  uv pip install -r requirements.txt"
    exit 1
fi

# Map level to pytest marker
get_marker() {
    case $1 in
        infra)
            echo "infrastructure"
            ;;
        integration)
            echo "integration"
            ;;
        functional)
            echo "functional"
            ;;
        scenario)
            echo "scenario"
            ;;
        all)
            echo ""
            ;;
    esac
}

# Run tests
run_tests() {
    local marker="$1"
    local marker_opt=""

    if [[ -n "$marker" ]]; then
        marker_opt="-m $marker"
    fi

    echo -e "${BLUE}Running E2E tests (Level: $LEVEL)${NC}"
    echo "=========================================="

    cd "$SCRIPT_DIR"

    # Build pytest command
    local cmd="pytest $marker_opt $VERBOSE $STOP_ON_FAILURE $PARALLEL $COVERAGE"

    echo -e "${YELLOW}Command: $cmd${NC}"
    echo ""

    # Run pytest
    if $cmd; then
        echo ""
        echo -e "${GREEN}All tests passed!${NC}"
        return 0
    else
        echo ""
        echo -e "${RED}Some tests failed!${NC}"
        return 1
    fi
}

# Check infrastructure status
check_infrastructure() {
    echo -e "${BLUE}Checking infrastructure status...${NC}"

    # Check if Docker is running
    if ! docker info &> /dev/null; then
        echo -e "${RED}Docker is not running${NC}"
        return 1
    fi

    # Check containers
    local containers=(
        "claude-monitor-spring-app-1"
        "claude-monitor-prometheus-1"
        "claude-monitor-loki-1"
        "claude-monitor-monitor-agent-1"
    )

    local all_running=true
    for container in "${containers[@]}"; do
        if docker ps --format '{{.Names}}' | grep -q "^${container}$"; then
            echo -e "  ${GREEN}✓${NC} $container"
        else
            echo -e "  ${RED}✗${NC} $container (not running)"
            all_running=false
        fi
    done

    if $all_running; then
        echo -e "${GREEN}All containers are running${NC}"
        return 0
    else
        echo -e "${YELLOW}Warning: Some containers are not running${NC}"
        echo "Run 'docker-compose up -d' from $PROJECT_ROOT to start them"
        return 1
    fi
}

# Main execution
main() {
    echo "=========================================="
    echo "  Claude Monitor E2E Test Runner"
    echo "=========================================="
    echo ""

    # Check infrastructure for scenario tests
    if [[ "$LEVEL" == "scenario" || "$LEVEL" == "all" ]]; then
        check_infrastructure || echo -e "${YELLOW}Continuing anyway...${NC}"
        echo ""
    fi

    # Get marker
    local marker=$(get_marker "$LEVEL")

    # Run tests
    run_tests "$marker"
}

main
