#!/usr/bin/env bash

green='\033[0;32m'
red='\033[0;31m'
cyan='\033[0;36m'
yellow='\033[0;33m'
reset='\033[0m'

bold='\033[1m'

echo -e "${green}${bold}Starting setup...${reset}"

# Check existence of config.ini
if [ -f config.ini ]; then
    echo -e "${yellow}${bold}config.ini already exists. Skipping creation.${reset}"
else
  # Get bot token
  echo -ne "${cyan}${bold}Enter your bot token:${reset} "
  read -r bot_token

  cp config.ini.example config.ini

  # Replace the placeholder in config.ini with the actual bot token
  sed -i "s/BOT_TOKEN/$bot_token/" config.ini
  echo -e "${green}${bold}config.ini created successfully.${reset}"
fi

# Check docker installation
if ! command -v docker &> /dev/null
then
    echo -e "${red}${bold}Docker is not installed.${reset}"

    # Offer a solution to the problem
    echo -ne "${yellow}${bold}Would you like to install Docker? (y/n):${reset} "
    read -r install_docker

    if [[ $install_docker == "y" ]]; then
        # Install Docker
        echo -e "${cyan}${bold}Installing Docker...${reset}"

        # Get the package manager
        if command -v apt &> /dev/null; then
            # For Debian-based systems
            sudo apt update
            sudo apt install -y docker.io docker-compose docker-buildx
        elif command -v dnf &> /dev/null; then
            # For Fedora-based systems
            sudo dnf install -y docker docker-compose
        elif command -v pacman &> /dev/null; then
            # For Arch-based systems
            sudo pacman -Sy --noconfirm docker docker-compose docker-buildx
        else
            echo -e "${red}${bold}Unsupported package manager. Please install Docker manually.${reset}"
            exit 1
        fi

        # check support for systemd
        if command -v systemctl &> /dev/null; then
            # For systems with systemd
            sudo systemctl enable docker
            sudo systemctl start docker
        else
            sudo service docker start
            echo -e "${yellow}${bold}Warning: Your system does not support
            systemd. Please set up Docker to start on boot manually.${reset}"
        fi

        echo -e "${green}${bold}Docker installed and started successfully.${reset}"
    else
        echo -e "${red}${bold}Please install Docker and try again.${reset}"
        exit 1
    fi
fi

# Check if Docker or Docker-desktop is running
if ! docker info &> /dev/null; then
    echo -e "${red}${bold}Docker is not running.${reset}"
    exit 1
fi

docker_compose="docker compose"

# Check docker compose else set it to docker-compose
if ! command -v $docker_compose &> /dev/null; then
    echo -e "${yellow}${bold}Docker not supports command 'docker compose'. Trying 'docker-compose'...${reset}"
    docker_compose="docker-compose"

    if ! command -v $docker_compose &> /dev/null; then
        echo -e "${red}${bold}Docker compose is not installed. Please install it manually.${reset}"
        exit 1
    fi
fi

# Check if image exists and remove it
if docker image inspect telegram-bot &> /dev/null; then
    echo -e "${yellow}${bold}Image already exists. Removing...${reset}"

    command -v $docker_compose down &> /dev/null

    # Check if the image is running
    if docker ps -q --filter "ancestor=telegram-bot" &> /dev/null; then
        echo -e "${red}${bold}Image is running. Stopping...${reset}"
        docker stop $(docker ps -q --filter "ancestor=telegram-bot")
        docker rm $(docker ps -aq --filter "ancestor=telegram-bot")
    fi

    docker rmi telegram-bot
fi

echo -e "${bold}Starting docker compose...${reset}"

$docker_compose up -d --build

if [ $? -ne 0 ]; then
    echo -e "${red}${bold}Failed to start docker compose.${reset}"
    exit 1
fi

echo -e "${green}${bold}Docker compose started successfully.${reset}"

echo -ne "${cyan}${bold}Remove build cache? (y/n)${reset}: "
read -r remove_cache

if [[ $remove_cache == "y" ]]; then
    echo -e "${yellow}${bold}Removing build cache...${reset}"
    docker builder prune -f
fi

echo -e "${green}${bold}Setup completed successfully.${reset}"
