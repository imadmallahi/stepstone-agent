from stepstone_agent import StepStoneAgent


def main():
    agent = StepStoneAgent()
    try:
        agent.run()
    finally:
        agent.close()


if __name__ == "__main__":
    main()
