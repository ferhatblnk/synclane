using System.Text;
using System.Text.RegularExpressions;

namespace SyncLane.Tests;

/// <summary>
/// llms-full.txt is every page llms.txt links to, outside its optional section, in one file, for an assistant that reads
/// one URL instead of following links. It is generated like the recipe schema: the file in the repository is compared
/// with what the pages say now; run with SYNCLANE_WRITE_LLMS=1 to write it after changing a page.
/// </summary>
public partial class LlmsTextTests
{
    private const string Raw = "https://raw.githubusercontent.com/synclane-dev/synclane/main/";

    [Fact]
    public void The_full_text_is_every_page_the_short_one_links_to()
    {
        var generated = Generate();
        var path = Path.Combine(Root(), "llms-full.txt");

        if (Environment.GetEnvironmentVariable("SYNCLANE_WRITE_LLMS") == "1")
            File.WriteAllText(path, generated);

        Assert.True(File.Exists(path) && File.ReadAllText(path).ReplaceLineEndings("\n") == generated,
            "llms-full.txt is not what the pages say now. Run the tests with SYNCLANE_WRITE_LLMS=1 to write it.");
    }

    [Fact]
    public void Every_page_the_short_text_links_to_is_in_the_repository()
    {
        var missing = Pages(File.ReadAllText(Path.Combine(Root(), "llms.txt")))
            .Where(page => !File.Exists(Path.Combine(Root(), page)))
            .ToList();

        Assert.Empty(missing);
    }

    private static string Generate()
    {
        var root = Root();
        var shortText = File.ReadAllText(Path.Combine(root, "llms.txt")).ReplaceLineEndings("\n");
        var main = shortText.Split("\n## Optional")[0];
        var introduction = main[..main.IndexOf("\n## ", StringComparison.Ordinal)].TrimEnd();

        var text = new StringBuilder(introduction).Append('\n');
        foreach (var page in Pages(main).Distinct())
        {
            var content = File.ReadAllText(Path.Combine(root, page)).ReplaceLineEndings("\n").Trim();
            text.Append("\n\n---\n\nSource: ").Append(Raw).Append(page).Append("\n\n");
            text.Append(page.EndsWith(".json", StringComparison.Ordinal) ? $"```json\n{content}\n```" : content).Append('\n');
        }

        return text.ToString();
    }

    private static IEnumerable<string> Pages(string text) => Link().Matches(text)
        .Select(match => match.Groups[1].Value)
        .Where(page => page != "llms-full.txt");

    private static string Root()
    {
        for (var directory = new DirectoryInfo(AppContext.BaseDirectory); directory is not null; directory = directory.Parent)
        {
            if (File.Exists(Path.Combine(directory.FullName, "SyncLane.slnx")))
                return directory.FullName;
        }

        throw new DirectoryNotFoundException(AppContext.BaseDirectory);
    }

    [GeneratedRegex(@"\]\(https://raw\.githubusercontent\.com/synclane-dev/synclane/main/([^)\s#]+)\)")]
    private static partial Regex Link();
}
