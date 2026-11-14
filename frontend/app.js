const appShell = document.querySelector("#appShell");
const form = document.querySelector("#messageForm");
const input = document.querySelector("#messageInput");
const sendButton = document.querySelector("#sendButton");
const welcome = document.querySelector("#welcome");
const chatThread = document.querySelector("#chatThread");
const suggestions = document.querySelector("#suggestions");
const rotatingTitle = document.querySelector("#rotatingTitle");
const composerEditing = document.querySelector("#composerEditing");
const cancelEditButton = document.querySelector("#cancelEditButton");
const chatList = document.querySelector("#chatList");
const historyEmpty = document.querySelector("#historyEmpty");
const historyToggle = document.querySelector("#historyToggle");
const newChatButton = document.querySelector("#newChatButton");
const topbarLabel = document.querySelector("#topbarLabel");
const sidebar = document.querySelector("#sidebar");
const sidebarToggle = document.querySelector("#sidebarToggle");
const sidebarBackdrop = document.querySelector("#sidebarBackdrop");
const deleteOverlay = document.querySelector("#deleteOverlay");
const cancelDelete = document.querySelector("#cancelDelete");
const confirmDelete = document.querySelector("#confirmDelete");
const storageKey = "fieldnote.conversations.v1";
const chatApiUrl = "https://fieldnote-health-chatbot-ygaf-eight.vercel.app/api/chat";
let conversations = loadConversations();
let activeConversationId = null;
let pendingDeleteId = null;
let pendingDeleteTrigger = null;
let isSending = false;
let expandedHistory = false;
let conversationRenderVersion = 0;
let editingMessageIndex = null;

function loadConversations() {
	try {
		const saved = JSON.parse(localStorage.getItem(storageKey) || "[]");
		return Array.isArray(saved) ? saved.filter((item) => item && item.id && Array.isArray(item.messages)) : [];
	} catch {
		return [];
	}
}

function persistConversations() {
	try {
		const saved = conversations.map(({ id, title, updatedAt, messages }) => ({
			id,
			title,
			updatedAt,
			messages: messages.map(({ role, text }) => ({ role, text }))
		}));
		localStorage.setItem(storageKey, JSON.stringify(saved));
	} catch {
		
	}
}

function renderIcons() {
	if (window.lucide) window.lucide.createIcons();
}

function getActiveConversation() {
	return conversations.find((conversation) => conversation.id === activeConversationId);
}

function isGreeting(text) {
	return /^(hi|hello|hey|hiya|howdy|good morning|good afternoon|good evening|greetings)(\s+there)?[\s,!.?]*$/i.test(text.trim());
}

function makeChatTitle(text) {
	const cleanText = text.replace(/\s+/g, " ").trim();
	return cleanText.length > 34 ? `${cleanText.slice(0, 34).trimEnd()}...` : cleanText || "New chat";
}

function updateSendButton() {
	sendButton.disabled = isSending || !input.value.trim();
	const editing = editingMessageIndex !== null;
	composerEditing.hidden = !editing;
	sendButton.setAttribute("aria-label", editing ? "Save edited message and resend" : "Send message");
	sendButton.title = editing ? "Save edited message and resend" : "Send message";
}

function closeSidebar() {
	sidebar.classList.remove("open");
	sidebarBackdrop.hidden = true;
	sidebarToggle.setAttribute("aria-expanded", "false");
}

function openDeleteConfirmation(conversationId, trigger) {
	pendingDeleteId = conversationId;
	pendingDeleteTrigger = trigger;
	deleteOverlay.hidden = false;
	document.body.style.overflow = "hidden";
	confirmDelete.focus();
}

function closeDeleteConfirmation() {
	deleteOverlay.hidden = true;
	document.body.style.overflow = "";
	pendingDeleteId = null;
	if (pendingDeleteTrigger?.isConnected) pendingDeleteTrigger.focus();
	pendingDeleteTrigger = null;
}

function appendMessage(role, text, messageIndex = null) {
	const message = document.createElement("article");
	message.className = `message ${role}`;
	const avatar = document.createElement("span");
	avatar.className = "message-avatar";
	const avatarIcon = document.createElement("i");
	avatarIcon.dataset.lucide = role === "assistant" ? "heart" : "user-round";
	avatar.append(avatarIcon);
	const content = document.createElement("div");
	content.className = "message-content";
	if (text) {
		const paragraph = document.createElement("p");
		paragraph.textContent = text;
		content.append(paragraph);
	}
	message.append(avatar, content);
	if (role === "user" && messageIndex !== null) {
		const editButton = document.createElement("button");
		editButton.type = "button";
		editButton.className = "message-edit-button";
		editButton.title = "Edit message";
		editButton.setAttribute("aria-label", "Edit message");
		const editIcon = document.createElement("i");
		editIcon.dataset.lucide = "ellipsis";
		editButton.append(editIcon);
		editButton.addEventListener("click", () => startEditingMessage(messageIndex));
		message.append(editButton);
	}
	chatThread.append(message);
	renderIcons();
	return message;
}

function startEditingMessage(messageIndex) {
	if (isSending) return;
	const conversation = getActiveConversation();
	const message = conversation?.messages[messageIndex];
	if (message?.role !== "user") return;
	editingMessageIndex = messageIndex;
	input.value = message.text;
	updateSendButton();
	input.focus();
	input.setSelectionRange(input.value.length, input.value.length);
}

function cancelMessageEdit() {
	if (editingMessageIndex === null) return;
	editingMessageIndex = null;
	input.value = "";
	updateSendButton();
	input.focus();
}

function renderHistory() {
	chatList.replaceChildren();
	historyEmpty.hidden = conversations.length > 0;
	if (!conversations.length) chatList.append(historyEmpty);
	const sortedConversations = [...conversations].sort((a, b) => b.updatedAt - a.updatedAt);
	historyToggle.hidden = sortedConversations.length <= 5;
	historyToggle.textContent = expandedHistory ? "Show fewer chats" : "Show more chats";
	historyToggle.setAttribute("aria-expanded", String(expandedHistory));
	const visibleConversations = expandedHistory ? sortedConversations : sortedConversations.slice(0, 5);
	for (const conversation of visibleConversations) {
		const entry = document.createElement("div");
		entry.className = "history-entry";
		const button = document.createElement("button");
		button.type = "button";
		button.className = `history-item${conversation.id === activeConversationId ? " active" : ""}`;
		button.setAttribute("aria-current", conversation.id === activeConversationId ? "true" : "false");
		const icon = document.createElement("i");
		icon.dataset.lucide = "message-square";
		const title = document.createElement("span");
		title.className = "history-title";
		title.textContent = conversation.title || "New chat";
		button.append(icon, title);
		button.addEventListener("click", () => void showConversation(conversation.id));
		const actions = document.createElement("div");
		actions.className = "history-actions";
		const menuButton = document.createElement("button");
		menuButton.type = "button";
		menuButton.className = "history-menu-button";
		menuButton.setAttribute("aria-label", `Options for ${conversation.title}`);
		menuButton.setAttribute("aria-haspopup", "menu");
		menuButton.setAttribute("aria-expanded", "false");
		menuButton.title = "Chat options";
		const menuIcon = document.createElement("i");
		menuIcon.dataset.lucide = "ellipsis";
		menuButton.append(menuIcon);
		const menu = document.createElement("div");
		menu.className = "history-menu";
		menu.setAttribute("role", "menu");
		menu.hidden = true;
		const deleteButton = document.createElement("button");
		deleteButton.type = "button";
		deleteButton.className = "history-delete";
		deleteButton.setAttribute("role", "menuitem");
		const deleteIcon = document.createElement("i");
		deleteIcon.dataset.lucide = "trash-2";
		const deleteLabel = document.createElement("span");
		deleteLabel.textContent = "Delete chat";
		deleteButton.append(deleteIcon, deleteLabel);
		menu.append(deleteButton);
		menuButton.addEventListener("click", (event) => {
			event.stopPropagation();
			for (const openMenu of chatList.querySelectorAll(".history-menu")) {
				if (openMenu !== menu) {
					openMenu.hidden = true;
					openMenu.parentElement.querySelector(".history-menu-button").setAttribute("aria-expanded", "false");
					openMenu.closest(".history-entry").classList.remove("menu-open");
				}
			}
			menu.hidden = !menu.hidden;
			menuButton.setAttribute("aria-expanded", String(!menu.hidden));
			entry.classList.toggle("menu-open", !menu.hidden);
		});
		deleteButton.addEventListener("click", (event) => {
			event.stopPropagation();
			menu.hidden = true;
			menuButton.setAttribute("aria-expanded", "false");
			entry.classList.remove("menu-open");
			openDeleteConfirmation(conversation.id, menuButton);
		});
		actions.append(menuButton, menu);
		entry.append(button, actions);
		chatList.append(entry);
	}
	renderIcons();
}

historyToggle.addEventListener("click", () => {
	expandedHistory = !expandedHistory;
	renderHistory();
});

function deleteConversation(conversationId) {
	conversations = conversations.filter((conversation) => conversation.id !== conversationId);
	persistConversations();
	if (activeConversationId === conversationId) startNewChat();
	else renderHistory();
}

function renderConversationSkeleton() {
	chatThread.replaceChildren();
	chatThread.setAttribute("aria-busy", "true");
	for (let index = 0; index < 4; index += 1) {
		const row = document.createElement("div");
		row.className = "chat-skeleton-message";
		row.setAttribute("aria-hidden", "true");
		const avatar = document.createElement("span");
		avatar.className = "chat-skeleton-avatar";
		const content = document.createElement("span");
		content.className = "chat-skeleton-content";
		content.innerHTML = '<span class="chat-skeleton-line"></span><span class="chat-skeleton-line"></span>';
		row.append(avatar, content);
		chatThread.append(row);
	}
}

async function showConversation(conversationId, { showSkeleton = true } = {}) {
	const conversation = conversations.find((item) => item.id === conversationId);
	if (!conversation) return;
	const renderVersion = ++conversationRenderVersion;
	activeConversationId = conversation.id;
	welcome.hidden = true;
	suggestions.hidden = true;
	chatThread.hidden = false;
	topbarLabel.textContent = conversation.title;
	appShell.classList.add("chat-active");
	renderHistory();
	closeSidebar();
	if (showSkeleton) {
		renderConversationSkeleton();
		await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
		if (renderVersion !== conversationRenderVersion || activeConversationId !== conversation.id) return;
	}
	chatThread.replaceChildren();
	conversation.messages.forEach((message, index) => appendMessage(message.role, message.text, index));
	chatThread.setAttribute("aria-busy", "false");
	chatThread.scrollTop = chatThread.scrollHeight;
}

function startNewChat() {
	conversationRenderVersion += 1;
	activeConversationId = null;
	editingMessageIndex = null;
	input.value = "";
	updateSendButton();
	chatThread.replaceChildren();
	chatThread.setAttribute("aria-busy", "false");
	chatThread.hidden = true;
	welcome.hidden = false;
	suggestions.hidden = false;
	topbarLabel.textContent = "Health assistant";
	appShell.classList.remove("chat-active");
	renderHistory();
	closeSidebar();
	input.focus();
}

function createConversation() {
	const id = window.crypto?.randomUUID ? window.crypto.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
	const conversation = { id, title: "New chat", updatedAt: Date.now(), messages: [] };
	conversations.push(conversation);
	activeConversationId = id;
	return conversation;
}

async function sendMessage(text) {
	if (!text) return;
	if (isSending) return;
	const conversation = getActiveConversation() || createConversation();
	if (editingMessageIndex !== null) {
		if (conversation.messages[editingMessageIndex]?.role !== "user") {
			editingMessageIndex = null;
			updateSendButton();
			return;
		}
		conversation.messages = conversation.messages.slice(0, editingMessageIndex);
		conversation.messages.push({ role: "user", text });
		if (editingMessageIndex === 0) conversation.title = makeChatTitle(text);
		editingMessageIndex = null;
	} else {
		conversation.messages.push({ role: "user", text });
		conversation.title = conversation.messages.length === 1 ? makeChatTitle(text) : conversation.title;
	}
	conversation.updatedAt = Date.now();
	persistConversations();
	void showConversation(conversation.id, { showSkeleton: false });
	const responseMessage = appendMessage("assistant", "Thinking...");
	const responseText = responseMessage.querySelector(".message-content p");
	isSending = true;
	updateSendButton();
	input.value = "";

	let replyText;
	let isModelReply = false;
	try {
		const response = await fetch(chatApiUrl, {
			method: "POST",
			headers: { "Content-Type": "application/json" },
			body: JSON.stringify({
				message: text,
				history: conversation.messages
					.slice(0, -1)
					.slice(-12)
					.filter((message) => message.text)
					.map(({ role, text: content }) => ({ role, content }))
			})
		});
		const result = await response.json();
		if (!response.ok) throw new Error(result.detail || "The AI service returned an error.");
		replyText = result.reply;
		isModelReply = true;
	} catch (error) {
		replyText = error instanceof TypeError
			? "No AI reply was generated because the backend could not be reached. Check that it is running, then try again."
			: `No AI reply was generated. ${error.message}`;
	}

	if (isModelReply) {
		conversation.messages.push({ role: "assistant", text: replyText });
	}
	conversation.updatedAt = Date.now();
	responseText.textContent = replyText;
	chatThread.scrollTop = chatThread.scrollHeight;
	persistConversations();
	renderHistory();
	isSending = false;
	updateSendButton();
}

input.addEventListener("input", updateSendButton);
cancelEditButton.addEventListener("click", cancelMessageEdit);
input.addEventListener("keydown", (event) => {
	if (event.key === "Escape" && editingMessageIndex !== null) {
		event.preventDefault();
		cancelMessageEdit();
		return;
	}
	if (event.key === "Enter" && !event.shiftKey) {
		event.preventDefault();
		form.requestSubmit();
	}
});
newChatButton.addEventListener("click", startNewChat);
sidebarToggle.addEventListener("click", () => {
	const isOpen = sidebar.classList.toggle("open");
	sidebarBackdrop.hidden = !isOpen;
	sidebarToggle.setAttribute("aria-expanded", String(isOpen));
});
sidebarBackdrop.addEventListener("click", closeSidebar);
cancelDelete.addEventListener("click", () => {
	closeDeleteConfirmation();
});
confirmDelete.addEventListener("click", () => {
	if (pendingDeleteId) deleteConversation(pendingDeleteId);
	closeDeleteConfirmation();
});
deleteOverlay.addEventListener("click", (event) => {
	if (event.target === deleteOverlay) closeDeleteConfirmation();
});

document.addEventListener("keydown", (event) => {
	if (!deleteOverlay.hidden && event.key === "Escape") {
		event.preventDefault();
		closeDeleteConfirmation();
		return;
	}
	if (!deleteOverlay.hidden && event.key === "Tab") {
		const focusable = [cancelDelete, confirmDelete];
		const first = focusable[0];
		const last = focusable[focusable.length - 1];
		if (event.shiftKey && document.activeElement === first) {
			event.preventDefault();
			last.focus();
		} else if (!event.shiftKey && document.activeElement === last) {
			event.preventDefault();
			first.focus();
		}
		return;
	}
	if (event.key === "Escape") {
		closeSidebar();
	}
});

for (const suggestion of suggestions.querySelectorAll(".suggestion")) {
	suggestion.addEventListener("click", () => {
		input.value = suggestion.textContent;
		updateSendButton();
		input.focus();
	});
}

form.addEventListener("submit", (event) => {
	event.preventDefault();
	void sendMessage(input.value.trim());
});


const headlineOptions = [
	"Want to feel healthier?",
	"Want to learn about wellness?",
	"Have a health concern to ask about?"
];
let headlineIndex = 0;
window.setInterval(() => {
	if (activeConversationId || document.hidden) return;
	headlineIndex = (headlineIndex + 1) % headlineOptions.length;
	rotatingTitle.classList.remove("title-text");
	void rotatingTitle.offsetWidth;
	rotatingTitle.textContent = headlineOptions[headlineIndex];
	rotatingTitle.classList.add("title-text");
}, 3400);

renderHistory();
renderIcons();