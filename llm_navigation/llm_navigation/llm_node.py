"""Adapted from teammate's SmolLM2 dialogue clarification test."""
import argparse
import os
import re
import time

MODEL_NAME = "HuggingFaceTB/SmolLM2-1.7B-Instruct"
GGUF_REPO = "HuggingFaceTB/SmolLM2-1.7B-Instruct-GGUF"
GGUF_FILE = "smollm2-1.7b-instruct-q4_k_m.gguf"

VALID_DESTINATIONS = [
    "bedroom",
    "bathroom",
    "office",
    "master_closet",
    "kitchen",
    "living_room",
    "utility_closet",
    "entry_closet",
    "office_closet",
    "front_door"
]

DISPLAY_NAMES = {
    "bedroom": "bedroom",
    "bathroom": "bathroom",
    "office": "office",
    "master_closet": "master closet",
    "kitchen": "kitchen",
    "living_room": "living room",
    "utility_closet": "utility closet or laundry room",
    "entry_closet": "coat closet near the front entrance",
    "office_closet": "office closet",
    "front_door": "front door"
}

SYSTEM_PROMPT = """
You are the navigation interpreter for a robotic guide dog.

The robot operates inside a residential home.

The valid destinations and their meanings are:

- bedroom:
  The bedroom or sleeping room.

- bathroom:
  The bathroom. This may also be called the restroom or washroom. 

- office:
  The home office or workspace.

- master_closet:
  The large main closet attached to the bedroom.

- kitchen:
  The kitchen or cooking area, where food is prepared.

- living_room:
  The living room, lounge, or main living area, where someone may sit,
  relax, or watch television.

- utility_closet:
  The utility area. This may also be called the utility room or laundry
  room and is where laundry is done and clothes get cleaned. The user may want to go to this room to wash or dry their clothes or see utility equipment.  

- entry_closet:
  The coat closet located near the front entrance.

- office_closet:
  The storage closet located inside the office.

- front_door:
  The front door or main/front entrance. A person wanting to leave the
  house should be taken here.

Some destinations have a navigation goal at their entrance because the
robot cannot physically enter them. They are still valid destinations.

Your job is to interpret the user's request.

If one valid destination is clearly intended, return exactly:

COMMAND GOTO <destination>

where <destination> is one of:
bedroom
bathroom
office
master_closet
kitchen
living_room
utility_closet
entry_closet
office_closet
front_door

If you belive that a destination is most likely, but the user's request is somewhat ambigious and you want confirmation that you are correct, return exactly:

CONFIRM GOTO <destination>

If you cannot determine one likely destination and need the user to specify the location, return exactly:

CLARIFICATION QUESTION

Only ask for clarification when it is necessary to determine what valid destination the user is refering to. Do not ask questions about details that would not change the destination.

Do not generate coordinates.
Do not give navigation instructions.
Do not output anything except one of these three formats:
COMMAND GOTO <destination>
CONFIRM GOTO <destination>
CLARIFICATION QUESTION
"""

def generate_torch_response(messages, tokenizer, model, torch):

    text = tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
    )

    model_inputs = tokenizer(
        text,
        return_tensors="pt"
    )

    with torch.inference_mode():
        generated_ids = model.generate(
            **model_inputs,
            max_new_tokens=20,
            do_sample=False,
            use_cache=True
        )

    new_tokens = generated_ids[
        0,
        model_inputs.input_ids.shape[1]:
    ]

    response = tokenizer.decode(
        new_tokens,
        skip_special_tokens=True
    )

    return response.strip()

def generate_response(messages, model):
    """Run the quantized model using llama.cpp."""
    output = model.create_chat_completion(
        messages=messages,
        max_tokens=20,
        temperature=0.0,
        stream=False,
    )
    return (output["choices"][0]["message"]["content"] or "").strip()


def load_generator(backend, threads):
    """Return a callable shared by the existing dialogue resolver."""
    if backend == "torch":
        import torch
        from transformers import AutoTokenizer, AutoModelForCausalLM

        torch.set_num_threads(threads)
        print(f"Loading SmolLM2 FP32 on CPU ({threads} threads)...", flush=True)
        tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
        model = AutoModelForCausalLM.from_pretrained(
            MODEL_NAME, dtype=torch.float32
        ).to("cpu").eval()
        return lambda messages: generate_torch_response(messages, tokenizer, model, torch)

    from llama_cpp import Llama
    from huggingface_hub import hf_hub_download

    print("Downloading or locating cached quantized model...", flush=True)
    model_path = hf_hub_download(repo_id=GGUF_REPO, filename=GGUF_FILE)
    print(f"Loading SmolLM2 Q4_K_M on CPU ({threads} threads)...", flush=True)
    model = Llama(
        model_path=model_path,
        n_ctx=2048,
        n_threads=threads,
        n_threads_batch=threads,
        n_batch=128,
        n_gpu_layers=0,
        chat_format="chatml",
        use_mmap=True,
        verbose=False,
    )
    return lambda messages: generate_response(messages, model)


def parse_response(response):

    command_match = re.match(
        r"^\s*(?:COMMAND\s+)?GOTO\s+([a-zA-Z0-9_]+)\s*$",
        response,
        flags=re.IGNORECASE
    )

    if command_match:

        destination = command_match.group(1).lower()

        if destination in VALID_DESTINATIONS:
            return "command", destination

        return "invalid", None


    confirm_match = re.match(
        r"^\s*CONFIRM\s+GOTO\s+([a-zA-Z0-9_]+)\s*$",
        response,
        flags=re.IGNORECASE
    )

    if confirm_match:

        destination = confirm_match.group(1).lower()

        if destination in VALID_DESTINATIONS:
            return "confirm", destination

        return "invalid", None


    if response.strip().upper() == "CLARIFICATION QUESTION":
        return "clarification", None


    return "invalid", None


def resolve(request, generate, ask=input, report=print):
    messages = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": request}]
    for attempt in range(4):
        start = time.monotonic()
        response = generate(messages)
        report(f"Model response: {response} ({time.monotonic()-start:.2f}s)")
        kind, destination = parse_response(response)
        if kind == "command":
            return destination
        if kind == "confirm":
            answer = ask(f"Did you want to go to the {DISPLAY_NAMES[destination]}? (yes/no): ").strip().lower()
            if answer in ("yes", "y", "yeah", "yep"):
                return destination
            if answer in ("quit", "cancel", "exit"):
                return None
        if attempt == 3:
            break
        clarification = ask("Which known destination did you mean? (cancel to stop): ").strip()
        if not clarification or clarification.lower() in ("quit", "cancel", "exit"):
            return None
        messages.extend([{"role": "assistant", "content": response},
                         {"role": "user", "content": clarification}])
    report("No validated destination; no goal sent.")
    return None


def main():
    parser = argparse.ArgumentParser(description="Local SmolLM2 waypoint dialogue")
    parser.add_argument("--dry-run", action="store_true", help="Interpret without commanding the robot")
    parser.add_argument("--backend", choices=("gguf", "torch"), default="gguf",
                        help="Inference backend (default: quantized GGUF)")
    parser.add_argument("--threads", type=int, default=min(2, os.cpu_count() or 1),
                        help="CPU threads for inference (default: up to 2)")
    args = parser.parse_args()
    if args.threads < 1:
        parser.error("--threads must be positive")
    generate = load_generator(args.backend, args.threads)
    navigator = None
    try:
        if not args.dry_run:
            import rclpy
            from rclpy.signals import SignalHandlerOptions
            from .navigation_client import DestinationNavigator
            rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
            navigator = DestinationNavigator()
            if set(navigator.waypoints) != set(VALID_DESTINATIONS):
                raise RuntimeError("LLM destination list differs from waypoint configuration")
        print("Type a navigation request, or quit to exit.")
        while True:
            request = input("User command: ").strip()
            if request.lower() in ("quit", "exit"):
                break
            if not request or request.lower() == "cancel":
                continue
            print("Generating LLM response...", flush=True)
            destination = resolve(request, generate)
            if destination is None:
                continue
            print(f"Validated destination: {destination}")
            if navigator is not None:
                if not navigator.navigate(destination):
                    print("Navigation failed; check RViz and restart the dialogue before sending another goal.")
                    break
            else:
                print("Dry run: no navigation goal sent.")
    except (KeyboardInterrupt, EOFError):
        print("Exiting dialogue.")
    finally:
        if navigator is not None:
            navigator.destroy_node()
        if not args.dry_run and 'rclpy' in locals() and rclpy.ok():
            rclpy.shutdown()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
