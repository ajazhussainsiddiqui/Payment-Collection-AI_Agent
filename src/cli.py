import logging
from agent import Agent

logging.basicConfig(level=logging.INFO)

def main():
    agent = Agent()
    print("Payment Agent (type 'exit' to quit)")
    while True:
        user_input = input("You: ")
        if user_input.lower() in ("exit", "quit"):
            break
        response = agent.next(user_input)
        print(f"Agent: {response['message']}")

if __name__ == "__main__":
    main()