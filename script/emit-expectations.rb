#!/usr/bin/env ruby
# frozen_string_literal: true

# The pdfrb oracle: read every fixture and emit expectations/manifest.json.
#
# pdfrb is the reference implementation for the PDF suite; whatever it
# observes becomes the expectation that every other consumer must match.
# Run from the repository root:  ruby script/emit-expectations.rb

require "pdfrb"
require "stringio"
require "json"
require "digest"

root = File.expand_path("..", __dir__)
corpus = File.join(root, "corpus")

manifest = {
  "schema" => 1,
  "suite" => "pdf-testsuite",
  "oracle" => { "gem" => "pdfrb", "version" => Pdfrb::VERSION },
  "corpus" => {},
}

Dir.glob("#{corpus}/**/*.pdf").sort.each do |path|
  relative = path.delete_prefix("#{corpus}/")
  bytes = File.binread(path)
  entry = {
    "sha256" => Digest::SHA256.file(path).hexdigest,
    "size" => bytes.bytesize,
  }

  version = begin
    Pdfrb::Source::HeaderReader.read(StringIO.new(bytes))
  rescue StandardError
    nil
  end
  entry["version"] = version

  begin
    document = Pdfrb::Document.new(io: StringIO.new(bytes))
    entry["status"] = "ok"
    entry["xref_entries"] = document.xref ? document.xref.entries.size : 0
    entry["pages"] = begin
      document.pages.count
    rescue StandardError
      nil
    end
  rescue StandardError => e
    entry["status"] = "error"
    entry["error_class"] = e.class.name.split("::").last
    entry["error_message"] = e.message
  end

  manifest["corpus"][relative] = entry
end

File.write(File.join(root, "expectations", "manifest.json"),
           JSON.pretty_generate(manifest) + "\n")
puts "wrote expectations for #{manifest['corpus'].size} fixtures"
