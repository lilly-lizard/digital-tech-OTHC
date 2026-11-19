import pygame
import random
import sys

# from helper_functions import get_player_count, convert_white_to_transparent, MAX_PLAYER_COUNT
# --- helper_functions.py ---

MAX_PLAYER_COUNT = 4

def get_player_count():
	while True:
		try:
			# Read input from the terminal
			user_input = input(f"Enter the player count (number between 1 and {MAX_PLAYER_COUNT}): ")

			# Attempt to convert the input to an integer
			number = int(user_input)

			# Verify if the number is within the acceptable range
			if 1 <= number <= MAX_PLAYER_COUNT:
				return number
			else:
				print(f"Invalid range. Please enter a number from 1 to {MAX_PLAYER_COUNT}.")

		except ValueError:
			# Handle cases where the input is not a valid integer (e.g. letters, symbols)
			print("Invalid input. Please enter a whole number.")

# Remove white/light-gray background pixels around the sprite (do this once on raw image)
def convert_white_to_transparent(sprite_raw):
	SPRITE_RAW_SIZE = sprite_raw.get_size()
	for x in range(SPRITE_RAW_SIZE[0]):
		for y in range(SPRITE_RAW_SIZE[1]):
			r, g, b, a = sprite_raw.get_at((x, y))
			if r > 215 and g > 215 and b > 215 and abs(r - g) < 10 and abs(g - b) < 10:
				sprite_raw.set_at((x, y), (255, 255, 255, 0))

# --- INITIALIZATION ---
pygame.init()

player_count = get_player_count()

# Initial window dimensions matching the 5x6 landscape grid aspect ratio
BOARD_WIDTH = 1050
BOARD_HEIGHT = 750
UI_HEIGHT = 110
SCREEN_WIDTH = BOARD_WIDTH
SCREEN_HEIGHT = BOARD_HEIGHT + UI_HEIGHT

screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.RESIZABLE)
pygame.display.set_caption("Cat Board Game")
clock = pygame.time.Clock()

# Fonts (base font sizes)
font_large = pygame.font.SysFont("arial", 30, bold=True)
font_medium = pygame.font.SysFont("arial", 22)
font_small = pygame.font.SysFont("arial", 18)

# --- LOAD & SCALE IMAGES ---
FILE_NAME_BOARD = "grid-v2-x30-arrows.png"
FILE_NAMES_CATS = [
	"cat-orange.jpg",
	"cat-black.jpg",
	"cat-grey.jpg",
	"cat-stripes.jpg"
]
PLAYER_NAMES = [
	"Orange Cat",
	"Black Cat",
	"Grey Cat",
	"Stripes Cat"
]

def load_image(file_name):
	try:
		raw = pygame.image.load(file_name).convert_alpha()
	except FileNotFoundError:
		print(f"Error: {file_name} not found in the script directory.")
		sys.exit()
	return raw

board_raw = load_image(FILE_NAME_BOARD)
sprites_raw = []
for i in range(MAX_PLAYER_COUNT):
	sprites_raw.append(load_image(FILE_NAMES_CATS[i]))
	convert_white_to_transparent(sprites_raw[i])

# --- BOARD PATH MAPPING ---
# Exact (row, col) path from Square 1 to Square 30 following the arrows
PATH_COORDS = [
	(4, 5), # 1  (Bottom right)
	(4, 4), # 2
	(4, 3), # 3
	(4, 2), # 4
	(4, 1), # 5
	(4, 0), # 6  (Bottom left)
	(3, 0), # 7  (Row up)
	(3, 1), # 8
	(3, 2), # 9
	(3, 3), # 10
	(3, 4), # 11
	(3, 5), # 12 (Right side)
	(2, 5), # 13 (Row up)
	(2, 4), # 14
	(2, 3), # 15
	(2, 2), # 16
	(2, 1), # 17
	(2, 0), # 18 (Left side)
	(1, 0), # 19 (Row up)
	(1, 1), # 20
	(1, 2), # 21
	(1, 3), # 22
	(1, 4), # 23
	(1, 5), # 24 (Right side)
	(0, 5), # 25 (Top right)
	(0, 4), # 26
	(0, 3), # 27
	(0, 2), # 28
	(0, 1), # 29
	(0, 0), # 30 (Finish - Top left)
]

def get_cell_center(row, col, b_width, b_height):
	"""Returns the (x, y) pixel center dynamically based on current board dimensions."""
	margin_x = b_width * 0.042
	margin_y = b_height * 0.058
	grid_w = b_width - (2 * margin_x)
	grid_h = b_height - (2 * margin_y)
	cell_w = grid_w / 6
	cell_h = grid_h / 5

	x = margin_x + (col + 0.5) * cell_w
	y = margin_y + (row + 0.5) * cell_h
	return (int(x), int(y))

def get_player_offset(player_idx, total_players, cell_w, cell_h):
	"""Offsets sprites slightly so multiple cats on the same square don't completely hide one another."""
	if total_players == 1:
		return (0, 0)
	offsets_2 = [(-0.18, 0.0), (0.18, 0.0)]
	offsets_4 = [(-0.18, -0.16), (0.18, -0.16), (-0.18, 0.16), (0.18, 0.16)]
	if total_players == 2:
		dx, dy = offsets_2[player_idx]
	elif total_players == 3:
		offsets_3 = [(-0.20, -0.12), (0.20, -0.12), (0.0, 0.18)]
		dx, dy = offsets_3[player_idx]
	else:
		dx, dy = offsets_4[player_idx]
	return (int(dx * cell_w), int(dy * cell_h))

# --- GAME STATE VARIABLES ---
current_indices = [0] * player_count
target_indices = [0] * player_count
active_player = 0
winner = None
dice_value = None
is_rolling = False
roll_timer = 0
move_timer = 0
game_won = False

def reset_game():
	global current_indices, target_indices, active_player, winner
	global dice_value, is_rolling, roll_timer, move_timer, game_won
	current_indices = [0] * player_count
	target_indices = [0] * player_count
	active_player = 0
	winner = None
	dice_value = None
	is_rolling = False
	roll_timer = 0
	move_timer = 0
	game_won = False

def is_active_player_moving():
	return current_indices[active_player] < target_indices[active_player]

def trigger_roll():
	global is_rolling, roll_timer
	if not is_rolling and not is_active_player_moving() and not game_won:
		is_rolling = True
		roll_timer = 18

# --- MAIN GAME LOOP ---
running = True
while running:
	current_w, current_h = screen.get_size()

	# Keep board proportional to window width, reserving 110px at bottom for UI
	curr_board_height = max(200, current_h - 110)
	curr_board_width = current_w

	cell_w = curr_board_width / 6
	cell_h = curr_board_height / 5

	# Rescale board image dynamically to fit current window size
	scaled_board_img = pygame.transform.smoothscale(board_raw, (curr_board_width, curr_board_height))

	# Recalculate cell centers based on current window dimensions
	square_centers = [get_cell_center(r, c, curr_board_width, curr_board_height) for r, c in PATH_COORDS]

	# Dynamic roll button positioning on the UI bar
	roll_button = pygame.Rect(current_w - 240, curr_board_height + 25, 200, 55)

	for event in pygame.event.get():
		if event.type == pygame.QUIT:
			running = False

		# Handle window resizing event
		elif event.type == pygame.VIDEORESIZE:
			screen = pygame.display.set_mode((event.w, event.h), pygame.RESIZABLE)

		elif event.type == pygame.KEYDOWN:
			if event.key == pygame.K_SPACE:
				if game_won:
					reset_game()
				else:
					trigger_roll()
			elif event.key == pygame.K_r:
				reset_game()

		elif event.type == pygame.MOUSEBUTTONDOWN:
			if event.button == 1 and roll_button.collidepoint(event.pos):
				if game_won:
					reset_game()
				else:
					trigger_roll()

	# --- UPDATE LOGIC ---
	if is_rolling:
		dice_value = random.randint(1, 6)
		roll_timer -= 1
		if roll_timer <= 0:
			is_rolling = False
			start_pos = current_indices[active_player]
			target_indices[active_player] = min(start_pos + dice_value, len(square_centers) - 1)
			move_timer = 10

	elif is_active_player_moving():
		move_timer -= 1
		if move_timer <= 0:
			current_indices[active_player] += 1
			move_timer = 10

			# Check if active player reached the final square
			if current_indices[active_player] == len(square_centers) - 1:
				game_won = True
				winner = active_player
			# If step finished and haven't reached target yet, keep moving; otherwise pass turn
			elif current_indices[active_player] == target_indices[active_player]:
				active_player = (active_player + 1) % player_count

	# --- RENDERING ---
	screen.fill((245, 246, 250))

	# Draw scaled game board
	screen.blit(scaled_board_img, (0, 0))

	# Slightly smaller sprites when multiple players share the board
	scale_factor = 0.7 if player_count == 1 else 0.52
	sprite_size_w = int(cell_w * scale_factor)
	sprite_size_h = int(cell_h * scale_factor)

	# Draw non-active players first, then active player on top so they stand out
	draw_order = [idx for idx in range(player_count) if idx != active_player] + [active_player]

	for i in draw_order:
		scaled_sprite_img = pygame.transform.smoothscale(
			sprites_raw[i], (max(20, sprite_size_w), max(20, sprite_size_h))
		)
		base_x, base_y = square_centers[current_indices[i]]
		off_x, off_y = get_player_offset(i, player_count, cell_w, cell_h)
		sprite_rect = scaled_sprite_img.get_rect(center=(base_x + off_x, base_y + off_y))
		screen.blit(scaled_sprite_img, sprite_rect)

		# Highlight active player's sprite with a subtle border when game is ongoing
		if i == active_player and not game_won:
			pygame.draw.rect(screen, (52, 152, 219), sprite_rect.inflate(6, 6), width=3, border_radius=8)

	# Draw Bottom UI Bar
	ui_height_val = current_h - curr_board_height
	pygame.draw.rect(screen, (35, 40, 50), (0, curr_board_height, current_w, ui_height_val))

	# Status / Dice Text
	active_name = PLAYER_NAMES[active_player]
	active_sq = current_indices[active_player] + 1
	positions_summary = "  |  ".join(
		[f"{PLAYER_NAMES[p]}: Sq {current_indices[p] + 1}" for p in range(player_count)]
	)

	if game_won:
		winner_name = PLAYER_NAMES[winner]
		status_text = f"🎉 Purr-fect! {winner_name} reached Square 30!"
		sub_text = "Press SPACE, R, or click 'Play Again' to restart."
	elif is_rolling:
		status_text = f"{active_name} rolling... [ {dice_value} ]"
		sub_text = positions_summary
	elif is_active_player_moving():
		status_text = f"{active_name} rolled {dice_value}! Moving..."
		sub_text = f"{active_name}: Square {active_sq} -> {target_indices[active_player] + 1}"
	else:
		dice_display = f"Last Roll: {dice_value}  |  " if dice_value else ""
		status_text = f"{dice_display}{active_name}'s Turn (Sq {active_sq}/30)"
		sub_text = positions_summary

	screen.blit(font_large.render(status_text, True, (255, 255, 255)), (30, curr_board_height + 15))
	screen.blit(font_small.render(sub_text, True, (180, 190, 205)), (30, curr_board_height + 58))

	# Draw Roll / Play Again Button
	btn_color = (46, 204, 113) if game_won else (52, 152, 219)
	if is_rolling or is_active_player_moving():
		btn_color = (127, 140, 141)

	pygame.draw.rect(screen, btn_color, roll_button, border_radius=10)
	btn_label = "Play Again" if game_won else "Roll Dice"
	label_surf = font_medium.render(btn_label, True, (255, 255, 255))
	screen.blit(label_surf, label_surf.get_rect(center=roll_button.center))

	pygame.display.flip()
	clock.tick(60)

pygame.quit()
sys.exit()
