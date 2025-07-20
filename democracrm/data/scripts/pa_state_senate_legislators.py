import csv
import feedparser

# Replace with the URL of the RSS feed you want to parse
rss_feed_url = "https://www.legis.state.pa.us/WU01/LI/RSS/SenateMembers.xml" 

# Parse the RSS feed
feed = feedparser.parse(rss_feed_url)
output = open('pa_state_senate_data.csv', 'w')
for entry in feed.entries:
    output.write(f'{entry}')
output.close()

# Accessing feed metadata (e.g., title, description, link)
print("Feed Title:", feed.feed.title)
print("Feed Description:", feed.feed.description)
print("Feed Link:", feed.feed.link)
print(f"Feed Entries: {len(feed.entries)}")

# Accessing and iterating through feed entries (articles, items)
print("\nEntries:")
for entry in feed.entries:
    record = {}
    record['name']: entry.title
    record['links'] = entry.links
    record['summary'] = ''

    print(entry)
    # print("  Title:", entry.title)
    # print("  Link:", entry.link)
    # print("  Published Date:", entry.published)
    # print("  Summary:", entry.summary)
    print("-" * 20)

