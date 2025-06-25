import re
import json
import sys
import argparse

def parse_fountain_to_json(fountain_text):
    """
    Parses a fountain-formatted text into a JSON structure following the screenplay schema.
    Organizes semantically related elements into coherent structures.

    Args:
        fountain_text (str): The fountain-formatted screenplay text

    Returns:
        dict: A dictionary representation of the screenplay following the JSON schema

    Examples:
        >>> text = "Title: My Screenplay\\nAuthor: John Doe\\n\\nINT. LIVING ROOM - DAY\\n\\nJOHN\\nHello world."
        >>> result = parse_fountain_to_json(text)
        >>> result["title"] == "My Screenplay"
        True
        >>> result["author"] == "John Doe"
        True
        >>> result["content"][0]["type"] == "scene_heading"
        True
        >>> result["content"][1]["type"] == "dialogue"
        True
        >>> result["content"][1]["speaker"] == "JOHN"
        True
        >>> result["content"][1]["text"] == "Hello world."
        True
    """
    # Initialize the screenplay structure
    screenplay = {
        "title": "",
        "author": "",
        "version": "",
        "metadata": {
            "copyright": "",
            "contact": "",
            "date": ""
        },
        "content": []
    }

    # Split into lines for processing
    lines = fountain_text.splitlines()

    # Process title page metadata
    i = 0
    in_title_page = False

    while i < len(lines):
        line = lines[i].strip()

        # Check for title page markers
        if line.startswith("Title:"):
            in_title_page = True
            screenplay["title"] = line[6:].strip()
        elif line.startswith("Author:"):
            in_title_page = True
            screenplay["author"] = line[7:].strip()
        elif line.startswith("Version:"):
            in_title_page = True
            screenplay["version"] = line[8:].strip()
        elif line.startswith("Copyright:"):
            in_title_page = True
            screenplay["metadata"]["copyright"] = line[10:].strip()
        elif line.startswith("Contact:"):
            in_title_page = True
            screenplay["metadata"]["contact"] = line[8:].strip()
        elif line.startswith("Date:"):
            in_title_page = True
            screenplay["metadata"]["date"] = line[5:].strip()
        elif in_title_page and line == "":
            # Empty line after title page content means we're done with the title page
            i += 1
            break
        elif not in_title_page:
            # If we haven't seen any title page markers and reached a non-empty line,
            # we're already in the screenplay content
            break

        i += 1

    # Process screenplay content
    dialogue_mode = False
    current_speaker = ""
    current_dialogue = {
        "type": "dialogue",
        "speaker": "",
        "text": "",
        "parentheticals": []
    }

    # For handling multi-line notes
    note_mode = False
    current_note = ""

    while i < len(lines):
        line = lines[i].strip()
        i += 1

        # Skip empty lines and comments
        if not line or (line.startswith("/*") and line.endswith("*/")):
            continue

        # Skip boneyard sections
        if line.startswith("/*"):
            while i < len(lines) and not lines[i].strip().endswith("*/"):
                i += 1
            i += 1
            continue

        # Process multi-line notes
        if note_mode:
            if "]]" in line:
                # End of note
                current_note += " " + line.split("]]")[0]
                screenplay["content"].append({
                    "type": "note",
                    "text": current_note.strip()
                })
                current_note = ""
                note_mode = False

                # Process remainder of line after ]]
                remainder = line.split("]]")[1].strip()
                if remainder:
                    # Process remainder as new line
                    i -= 1  # Reprocess this line
                    lines[i] = remainder
                continue
            else:
                # Continue note
                current_note += " " + line
                continue

        # Start of note
        if line.startswith("[["):
            if "]]" in line:
                # Single line note
                note_text = line[2:line.find("]]")].strip()
                screenplay["content"].append({
                    "type": "note",
                    "text": note_text
                })

                # Process remainder of line after ]]
                remainder = line[line.find("]]")+2:].strip()
                if remainder:
                    # Process remainder as new line
                    i -= 1  # Reprocess this line
                    lines[i] = remainder
            else:
                # Start of multi-line note
                current_note = line[2:].strip()
                note_mode = True
            continue

        # Check for section headers
        section_match = re.match(r'^(#{1,5})\s+(.+)$', line)
        if section_match:
            depth = len(section_match.group(1))
            screenplay["content"].append({
                "type": "section",
                "text": section_match.group(2),
                "section_depth": depth
            })
            continue

        # Scene headings (start with INT, EXT, etc. or . for forced scene heading)
        if re.match(r'^(INT|EXT|INT\./EXT|I/E)[\s\.]', line, re.IGNORECASE) or line.startswith("."):
            # Check for scene numbers
            scene_number = ""
            scene_text = line

            if "#" in line:
                parts = line.split("#")
                if len(parts) >= 3:  # Has both opening and closing #
                    scene_text = parts[0].strip()
                    scene_number = parts[1].strip()

            screenplay["content"].append({
                "type": "scene_heading",
                "text": scene_text.lstrip('.'),
                "scene_number": scene_number
            })
            dialogue_mode = False
            continue

        # Character/Speaker line
        if re.match(r'^@?[A-Z][A-Z0-9\s]*(\(.*\))?$', line) and not dialogue_mode:
            # If we're starting new dialogue, store any previous dialogue
            if current_dialogue["speaker"] and (current_dialogue["text"] or current_dialogue["parentheticals"]):
                screenplay["content"].append(current_dialogue)

            # Start new dialogue element
            current_speaker = line.lstrip('@')
            dual_dialogue = False

            if current_speaker.endswith("^"):
                current_speaker = current_speaker[:-1].strip()
                dual_dialogue = True

            current_dialogue = {
                "type": "dialogue",
                "speaker": current_speaker,
                "text": "",
                "parentheticals": [],
                "dual_dialogue": dual_dialogue
            }
            dialogue_mode = True
            continue

        # Parenthetical
        if line.startswith("(") and line.endswith(")") and dialogue_mode:
            current_dialogue["parentheticals"].append(line)
            continue

        # Dialogue text
        if dialogue_mode:
            if current_dialogue["text"]:
                current_dialogue["text"] += " " + line
            else:
                current_dialogue["text"] = line
            continue

        # Transitions
        if re.match(r'^[A-Z\s]+TO:$', line) or (line.startswith(">") and line.endswith("<") and "TO:" in line):
            screenplay["content"].append({
                "type": "transition",
                "text": line.lstrip('>').rstrip('<')
            })
            dialogue_mode = False
            continue

        # Centered text
        if line.startswith(">") and line.endswith("<"):
            screenplay["content"].append({
                "type": "centered",
                "text": line[1:-1].strip()
            })
            continue

        # Page breaks
        if line.startswith("==="):
            screenplay["content"].append({
                "type": "page_break"
            })
            continue

        # Default to action
        screenplay["content"].append({
            "type": "action",
            "text": line
        })
        dialogue_mode = False

    # Add any final dialogue that wasn't added yet
    if current_dialogue["speaker"] and (current_dialogue["text"] or current_dialogue["parentheticals"]):
        screenplay["content"].append(current_dialogue)

    return screenplay

def process_file(input_file, output_file=None):
    """
    Processes a fountain file and converts it to JSON.

    Args:
        input_file (str): Path to the input fountain file
        output_file (str, optional): Path to the output JSON file. If not provided,
                                     it defaults to the input filename with .json extension.

    Returns:
        bool: True if conversion was successful, False otherwise

    Examples:
        >>> import tempfile
        >>> import os
        >>> temp_in = tempfile.NamedTemporaryFile(suffix='.fountain', delete=False)
        >>> temp_in.write(b"Title: Test Script\\n\\nINT. ROOM - DAY\\n\\nJOHN\\nHello world.")
        >>> temp_in.close()
        >>> temp_out = tempfile.NamedTemporaryFile(suffix='.json', delete=False)
        >>> temp_out.close()
        >>> process_file(temp_in.name, temp_out.name)
        True
        >>> os.path.exists(temp_out.name)
        True
        >>> os.remove(temp_in.name)
        >>> os.remove(temp_out.name)
    """
    try:
        with open(input_file, 'r', encoding='utf-8') as f:
            fountain_text = f.read()

        screenplay = parse_fountain_to_json(fountain_text)

        if output_file is None:
            output_file = input_file.rsplit('.', 1)[0] + '.json'

        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(screenplay, f, indent=2)

        print(f"Successfully converted {input_file} to {output_file}")
        return True

    except FileNotFoundError:
        print(f"Error: File {input_file} not found")
        return False
    except Exception as e:
        print(f"Error: {str(e)}")
        return False

def main():
    """
    Main function to handle command line arguments and process the fountain file.

    Examples:
        >>> import sys
        >>> sys.argv = ['fountain_to_json.py', 'dummy.fountain']
        >>> # This would call process_file('dummy.fountain') if the file existed
    """
    parser = argparse.ArgumentParser(description='Convert Fountain screenplay files to JSON')
    parser.add_argument('input_file', help='Path to the input .fountain file')
    parser.add_argument('-o', '--output', help='Path to the output .json file (default: same name as input with .json extension)')
    parser.add_argument('--pretty', action='store_true', help='Output pretty-printed JSON (default)')
    parser.add_argument('--compact', action='store_true', help='Output compact JSON without whitespace')

    args = parser.parse_args()

    # Validate input file extension
    if not args.input_file.endswith('.fountain'):
        print(f"Warning: Input file {args.input_file} does not have .fountain extension")

    # Process the file
    process_file(args.input_file, args.output)

if __name__ == "__main__":
    main()
