from user_agents import parse

URL_PATTERN = r"((http|https):\/\/([\w_-]+(?:(?:\.[\w_-]+)+))([\w.,@?^=%&:\/~+#-]*[\w@?^=%&\/~+#-]))"


def parse_user_agent(user_agent: str | None) -> str | None:
    if not user_agent:
        return None

    agent = parse(user_agent)

    browser = agent.browser.family
    browser_version = agent.browser.version_string
    os = agent.os.family

    parsed = f"{browser}"
    if browser_version:
        parsed += f" ({browser_version})"
    if os:
        parsed += f" / {os}"

    return parsed
