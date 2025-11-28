#!/usr/bin/env bash

green='\033[0;32m'
red='\033[0;31m'
cyan='\033[0;36m'
yellow='\033[0;33m'
reset='\033[0m'

bold='\033[1m'

echo -e "${green}${bold}Starting dev setup...${reset}"

# Get bot token
echo -ne "${cyan}${bold}Enter your bot token:${reset} "
read -r bot_token

cp config.ini.example config.ini

# Replace the placeholder in config.ini with the actual bot token
sed -i "s/BOT_TOKEN/$bot_token/" config.ini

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
            sudo apt install -y docker.io
        elif command -v dnf &> /dev/null; then
            # For Fedora-based systems
            sudo dnf install -y docker
        elif command -v pacman &> /dev/null; then
            # For Arch-based systems
            sudo pacman -Sy --noconfirm docker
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

# Using manual or automatic setup
echo -ne "${yellow}${bold}Would you like to use automatic setup? (y/n):${reset} "
read -r auto_setup

if [[ $auto_setup == "y" ]]; then
    echo -ne "${cyan}${bold}Enter redis password:${reset} "
    read -r redis_password

    echo -ne "${cyan}${bold}Enter image name (default: telegram-bot):${reset} "
    read -r image_name

    if [[ -z $image_name ]]; then
        image_name="telegram-bot"
    fi

    # Create .env file
    echo "REDIS_PASSWORD=$redis_password" > .env

    # Check if the image already exists and ask for rebuild
    if docker image inspect "$image_name" &> /dev/null; then
        echo -e "${yellow}${bold}Image $image_name already exists. Do you want to rebuild it? (y/n):${reset} "
        read -r rebuild_image

        if [[ $rebuild_image == "y" ]]; then
            # Remove the container which is using the image
            container_id=$(docker ps -aq --filter ancestor="$image_name")
            if [[ -n $container_id ]]; then
                echo -e "${yellow}${bold}Stopping and removing existing container...${reset}"
                docker stop "$container_id"
                docker rm "$container_id"
            fi

            echo -e "${cyan}${bold}Rebuilding image...${reset}"
            docker build -t "$image_name" -f .devcontainer/Dockerfile .

            if [[ $? -ne 0 ]]; then
                echo -e "${red}${bold}Failed to rebuild the Docker image.${reset}"
                exit 1
            fi
        else
            echo -e "${green}${bold}Using existing image $image_name.${reset}"
        fi
    else
        echo -e "${cyan}${bold}Building image...${reset}"
        docker build -t "$image_name" -f .devcontainer/Dockerfile .

        if [[ $? -ne 0 ]]; then
            echo -e "${red}${bold}Failed to build the Docker image.${reset}"
            exit 1
        fi
    fi

    echo -ne "${cyan}${bold}External SSH Port (default: 22):${reset} "
    read -r ssh_port

    echo -ne "${cyan}${bold}External Redis Port (default: 6379):${reset} "
    read -r redis_port

    echo -ne "${cyan}${bold}Connect this directory to the container? (y/n):${reset} "
    read -r connect_directory

    # Create Docker volume for cache app directory
    docker volume create "$image_name-cache"

    if [[ $connect_directory == "y" ]]; then
        echo -ne "${cyan}${bold}Enter directory name (default: ~/src):${reset} "
        read -r directory_name

        if [[ -z $directory_name ]]; then
            directory_name="/app/src"
        fi

        # Run the Docker container with the specified directory
        docker run -d \
            -v "$(pwd):$directory_name" \
            -v "$image_name-cache:/app" \
            -p "$ssh_port:22" -p "$redis_port:6379" \
            --env-file .env \
            -e SSH_PORT="$ssh_port" \
            -e REDIS_PORT="$redis_port" \
            "$image_name"

        if [[ $? -ne 0 ]]; then
            echo -e "${red}${bold}Failed to run the Docker container.${reset}"
            exit 1
        fi
    else
        # Run the Docker container without connecting the directory
        docker run -d \
            -v "$image_name-cache:/app" \
            -p "$ssh_port:22" \
            -p "$redis_port:6379" \
            --env-file .env \
            -e SSH_PORT="$ssh_port" \
            -e REDIS_PORT="$redis_port" \
            "$image_name"

        if [[ $? -ne 0 ]]; then
            echo -e "${red}${bold}Failed to run the Docker container.${reset}"
            exit 1
        fi
    fi

    echo -ne "${cyan}${bold}Remove build cache? (y/n)${reset}: "
    read -r remove_cache

    if [[ $remove_cache == "y" ]]; then
        echo -e "${yellow}${bold}Removing build cache...${reset}"
        docker builder prune -f
    fi

    echo -e "${green}${bold}Container started successfully.${reset}"
    echo -e "${green}${bold}You can now connect to the container using SSH.${reset}"

    echo "--------------------------"

    # Show details
    echo -e "${cyan}${bold}Container ID: $(docker ps -q --filter ancestor="$image_name")${reset}"
    echo -e "${cyan}${bold}User: app${reset}"
    echo -e "${cyan}${bold}User password: app${reset}"
    echo -e "${cyan}${bold}Redis port: $redis_port${reset}"
    echo -e "${cyan}${bold}SSH port: $ssh_port${reset}"

    echo "--------------------------"

    # Show the SSH command
    echo -e "${cyan}${bold}SSH command: ssh -p $ssh_port app@localhost${reset}"
    echo -e "${cyan}${bold}Redis command: redis-cli -h localhost -p $redis_port -a $redis_password${reset}"

    echo "--------------------------"

    echo -e "${green}${bold}Setup completed successfully.${reset}"
fi
